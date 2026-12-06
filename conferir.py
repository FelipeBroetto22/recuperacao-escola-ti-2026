"""Conferência do trabalho de Tecnologias Emergentes antes da entrega.

Uso, na raiz do repositório:

    python conferir.py
    python conferir.py --com-cache

Requer Python 3.10 ou superior e Docker em execução. Os containers e volumes são
criados em um projeto Compose separado (conferencia-te) e removidos ao final.
A porta definida em variante/te.json precisa estar livre.

OK em todos os itens indica que o formato básico está correto. A correção usa
casos adicionais e inclui a leitura do código e dos documentos.
"""
import argparse
import json
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

VARIANTE = {"porta_api_host": 8137, "limite_voluntarios": 4, "preco_entrada_usd_milhao": 0.30,
            "preco_saida_usd_milhao": 2.40, "execucoes_por_mes": 1800}
SOB_DEMANDA = ("testes", "mcp", "assistente")
FERRAMENTAS = {
    "consultar_parceiro": ["id"],
    "relatorio_projeto": ["projeto_id"],
    "registrar_atividade": ["projeto_id", "titulo", "inicio", "voluntario",
                            "horas_previstas_centesimos", "chave_idempotencia"],
}


def resultado(chave, nome, ok, detalhe=""):
    print(f"[{'OK   ' if ok else 'FALHA'}] {nome}" + (f"\n        {detalhe}" if detalhe and not ok else ""))
    sys.stdout.flush()
    return {"chave": chave, "nome": nome, "ok": ok, "detalhe": detalhe}


def rodar(comando, cwd, tempo=900):
    try:
        feito = subprocess.run(comando, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=tempo, stdin=subprocess.DEVNULL)
        return feito.returncode, feito.stdout, feito.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"tempo esgotado após {tempo} s"
    except FileNotFoundError:
        return 127, "", f"comando não encontrado: {comando[0]}"


def compose(projeto, *args):
    return ["docker", "compose", "-p", projeto, "--profile", "*", *args]


def compose_sem_profile(projeto, *args):
    return ["docker", "compose", "-p", projeto, *args]


def fim(texto, linhas=6):
    return " | ".join(texto.strip().splitlines()[-linhas:])[:600]


def ler_config(repo, projeto):
    codigo, saida, erro = rodar(compose(projeto, "config", "--format", "json"), repo, 120)
    if codigo != 0:
        return None, fim(erro)
    return json.loads(saida), ""


def conferir_variante(repo):
    try:
        dados = json.loads((Path(repo) / "variante" / "te.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as falha:
        return resultado("variante", "variante/te.json", False, str(falha))
    return resultado("variante", "variante/te.json com os valores do enunciado", dados == VARIANTE, json.dumps(dados))


def conferir_config(config):
    servicos = config.get("services", {})
    faltam = [s for s in ("api", "mocks", *SOB_DEMANDA) if s not in servicos]
    saida = [resultado("servicos", "serviços api, mocks, testes, mcp e assistente", not faltam, f"faltam {faltam}")]
    sem_profile = [s for s in SOB_DEMANDA if s in servicos and not servicos[s].get("profiles")]
    com_profile = [s for s in ("api", "mocks") if servicos.get(s, {}).get("profiles")]
    saida.append(resultado("profiles", "testes, mcp e assistente em profiles", not sem_profile and not com_profile,
                           f"sem profile {sem_profile}, com profile indevido {com_profile}"))
    api = servicos.get("api", {})
    portas = [(str(p.get("published")), int(p.get("target", 0))) for p in api.get("ports", [])]
    saida.append(resultado("porta", "api publicada em 8137 para a 8080", ("8137", 8080) in portas, f"portas {portas}"))
    ambiente = api.get("environment", {}) or {}
    urls = [str(ambiente.get(n, "")) for n in ("VIACEP_BASE_URL", "WEBHOOK_URL")]
    saida.append(resultado("nomes", "api acessa os mocks pelo nome do serviço",
                           all("//mocks" in u for u in urls), f"VIACEP_BASE_URL e WEBHOOK_URL: {urls}"))
    condicoes = [d.get("condition") for s in servicos.values() for d in (s.get("depends_on") or {}).values()]
    saida.append(resultado("dependencia", "depends_on com service_healthy", "service_healthy" in condicoes, str(condicoes)))
    volumes = [v for v in api.get("volumes", []) if v.get("type") == "volume" and v.get("source")]
    saida.append(resultado("volume", "volume nomeado na api", bool(volumes), str(api.get("volumes"))))
    return saida


def servicos_ativos(repo, projeto):
    _, saida, _ = rodar(compose(projeto, "ps", "--format", "json"), repo, 120)
    texto = saida.strip()
    if not texto:
        return []
    if texto.startswith("["):
        return json.loads(texto)
    return [json.loads(linha) for linha in texto.splitlines()]


def subir(repo, projeto):
    codigo, _, erro = rodar(compose_sem_profile(projeto, "up", "-d", "--wait", "--wait-timeout", "120"), repo, 600)
    ativos = {s["Service"]: s for s in servicos_ativos(repo, projeto)}
    saudaveis = all(ativos.get(n, {}).get("Health") == "healthy" for n in ("api", "mocks"))
    somente = set(ativos) == {"api", "mocks"}
    estado = {n: (s.get("State"), s.get("Health")) for n, s in ativos.items()}
    return resultado("up", "up sobe somente api e mocks, ambos saudáveis",
                     codigo == 0 and saudaveis and somente, f"{estado} {fim(erro) if codigo else ''}")


def construir(repo, projeto, com_cache):
    extra = [] if com_cache else ["--no-cache"]
    codigo, saida, erro = rodar(compose(projeto, "build", *extra), repo, 1500)
    return resultado("build", "build de todos os serviços", codigo == 0, fim(saida + erro))


def conferir_testes(repo, projeto):
    codigo, saida, erro = rodar(compose(projeto, "run", "--rm", "-T", "testes"), repo, 900)
    return resultado("testes", "docker compose run --rm testes", codigo == 0, fim(saida + erro))


def conferir_popular(repo, projeto):
    codigo, saida, erro = rodar(compose(projeto, "run", "--rm", "-T", "testes", "python", "scripts/popular.py"), repo, 600)
    ok = codigo == 0 and re.search(r"(?<![\d.])1(?![\d.])", saida) is not None
    return resultado("popular", "popular.py cria os dados e imprime o id 1", ok, f"saída: {fim(saida)} {fim(erro, 3)}")


def conferir_assistente(repo, projeto):
    codigo, saida, erro = rodar(compose(projeto, "run", "--rm", "-T", "assistente", "1"), repo, 600)
    try:
        dados = json.loads(saida.strip())
        ok = (codigo == 0 and dados["projeto_id"] == 1 and dados["risco"] in ("baixo", "medio", "alto")
              and all(isinstance(dados[c], str) and dados[c].strip() for c in ("resumo", "justificativa")))
    except (ValueError, KeyError, TypeError):
        ok = False
    registro = erro.lower()
    return [resultado("assistente", "assistente 1 imprime somente o JSON do contrato", ok, f"saída: {fim(saida)} {fim(erro, 3)}"),
            resultado("custo", "assistente registra tokens e custo em stderr",
                      "token" in registro and ("custo" in registro or "usd" in registro or "us$" in registro), fim(erro))]


def sessao_mcp(repo, projeto, mensagens, tempo=180):
    """Envia uma mensagem por vez e espera a resposta de cada pedido com id."""
    processo = subprocess.Popen(compose(projeto, "run", "--rm", "-T", "mcp"), cwd=repo, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace")
    linhas, erros = queue.Queue(), []
    threading.Thread(target=lambda: [linhas.put(l) for l in processo.stdout], daemon=True).start()
    threading.Thread(target=lambda: erros.extend(processo.stderr), daemon=True).start()
    respostas, ruido = {}, []
    try:
        for mensagem in mensagens:
            processo.stdin.write(json.dumps(mensagem, ensure_ascii=False) + "\n")
            processo.stdin.flush()
            limite = time.time() + tempo
            while "id" in mensagem and mensagem["id"] not in respostas and time.time() < limite:
                try:
                    linha = linhas.get(timeout=0.5).strip()
                except queue.Empty:
                    if processo.poll() is not None and linhas.empty():
                        break
                    continue
                if not linha:
                    continue
                try:
                    dado = json.loads(linha)
                    assert dado.get("jsonrpc") == "2.0"
                except (ValueError, AssertionError, AttributeError):
                    ruido.append(linha[:200])
                    continue
                if "id" in dado and "method" not in dado:
                    respostas[dado["id"]] = dado
        processo.stdin.close()
        processo.wait(timeout=60)
        encerrou = True
    except (OSError, subprocess.TimeoutExpired):
        processo.kill()
        encerrou = False
    while not linhas.empty():
        linha = linhas.get().strip()
        if linha and not linha.startswith("{"):
            ruido.append(linha[:200])
    return respostas, ruido, encerrou, "".join(erros)


def pedido(numero, metodo, parametros=None):
    base = {"jsonrpc": "2.0", "id": numero, "method": metodo}
    return base if parametros is None else {**base, "params": parametros}


def chamada(numero, ferramenta, argumentos):
    return pedido(numero, "tools/call", {"name": ferramenta, "arguments": argumentos})


def abertura():
    return [pedido(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "conferencia", "version": "1"}}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            pedido(2, "tools/list", {})]


def sucesso(resposta):
    return bool(resposta) and "result" in resposta and not resposta["result"].get("isError")


def recusa(resposta):
    return bool(resposta) and bool(resposta.get("result", {}).get("isError"))


def conferir_mcp(repo, projeto):
    mensagens = abertura() + [chamada(3, "relatorio_projeto", {"projeto_id": 1}),
                              chamada(4, "relatorio_projeto", {"projeto_id": "um"})]
    respostas, ruido, encerrou, erros = sessao_mcp(repo, projeto, mensagens)
    ferramentas = {f["name"] for f in respostas.get(2, {}).get("result", {}).get("tools", [])}
    return [resultado("mcp_lista", "MCP responde initialize e lista as três ferramentas",
                      1 in respostas and set(FERRAMENTAS) <= ferramentas, f"{sorted(ferramentas)} {fim(erros, 3)}"),
            resultado("mcp_stdout", "MCP escreve somente JSON-RPC em stdout e encerra no fim da entrada",
                      not ruido and encerrou, f"linhas fora do protocolo: {ruido[:3]}, encerrou: {encerrou}"),
            resultado("mcp_chamada", "relatorio_projeto responde sucesso e recusa argumento inválido",
                      sucesso(respostas.get(3)) and recusa(respostas.get(4)),
                      json.dumps([respostas.get(3), respostas.get(4)], ensure_ascii=False)[:400])]


def conferir_tokens(repo, projeto):
    codigo, saida, erro = rodar(compose(projeto, "run", "--rm", "-T", "testes", "python", "scripts/contar_tokens.py"), repo, 600)
    return resultado("tokens", "contar_tokens.py executa e imprime a tabela",
                     codigo == 0 and len(saida.strip().splitlines()) >= 3, fim(saida + erro))


def http(metodo, caminho, corpo=None, cabecalhos=None, porta=VARIANTE["porta_api_host"]):
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    requisicao = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", data=dados, method=metodo,
                                        headers={"Content-Type": "application/json", **(cabecalhos or {})})
    try:
        with urllib.request.urlopen(requisicao, timeout=20) as resposta:
            texto, status = resposta.read().decode("utf-8"), resposta.status
    except urllib.error.HTTPError as falha:
        texto, status = falha.read().decode("utf-8"), falha.code
    except OSError as falha:
        return 0, {"falha": str(falha)}
    try:
        return status, json.loads(texto) if texto else None
    except ValueError:
        return status, {"texto": texto[:300]}


def conferir_rota(repo, projeto):
    status, corpo = http("GET", "/projetos/1/voluntarios")
    lista = corpo.get("voluntarios") if isinstance(corpo, dict) else None
    formato = (status == 200 and corpo.get("projeto_id") == 1 and isinstance(lista, list)
               and len(lista) <= VARIANTE["limite_voluntarios"]
               and all({"voluntario", "atividades_concluidas", "horas_realizadas_centesimos"} <= set(i) for i in lista))
    ausente, _ = http("GET", "/projetos/999999/voluntarios")
    return resultado("rota_formato", "rota de voluntários no formato do enunciado e 404 para projeto inexistente",
                     formato and ausente == 404, f"projeto 1: {status} {str(corpo)[:200]}, inexistente: {ausente}")


def conferir_persistencia(repo, projeto):
    rodar(compose(projeto, "down", "--remove-orphans"), repo, 300)
    codigo, _, erro = rodar(compose_sem_profile(projeto, "up", "-d", "--wait", "--wait-timeout", "120"), repo, 600)
    status, _ = http("GET", "/projetos/1")
    return resultado("persistencia", "dados preservados após down e novo up", codigo == 0 and status == 200,
                     f"GET /projetos/1 devolveu {status} {fim(erro, 3) if codigo else ''}")


def volumes_com_nome_fixo(config, projeto):
    return [v.get("name") for v in (config.get("volumes") or {}).values()
            if v.get("name") and not v["name"].startswith(f"{projeto}_")]


def remover(repo, projeto, apagar_volumes=True):
    extra = ["-v"] if apagar_volumes else []
    rodar(compose(projeto, "down", "--remove-orphans", *extra), repo, 300)


def conferir_tudo(repo, projeto, com_cache):
    itens = [conferir_variante(repo)]
    config, falha = ler_config(repo, projeto)
    if config is None:
        return itens + [resultado("config", "compose.yaml válido", False, falha)]
    itens += conferir_config(config)
    fixos = volumes_com_nome_fixo(config, projeto)
    if fixos:
        return itens + [resultado("volume_fixo", "volumes sem name: fixo", False,
                                  f"remova name: dos volumes {fixos}, para a conferência não apagar os seus dados")]
    construido = construir(repo, projeto, com_cache)
    itens.append(construido)
    if not construido["ok"]:
        return itens
    remover(repo, projeto)
    ativo = subir(repo, projeto)
    itens.append(ativo)
    itens.append(conferir_testes(repo, projeto))
    itens.append(conferir_popular(repo, projeto))
    itens += conferir_assistente(repo, projeto)
    itens += conferir_mcp(repo, projeto)
    itens.append(conferir_tokens(repo, projeto))
    itens.append(conferir_rota(repo, projeto))
    itens.append(conferir_persistencia(repo, projeto))
    return itens


def principal():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(errors="replace")
    argumentos = argparse.ArgumentParser(description="Conferência antes da entrega")
    argumentos.add_argument("--com-cache", action="store_true", help="build com cache, mais rápido")
    argumentos.add_argument("--repo", default=".", help="raiz do repositório")
    opcoes = argumentos.parse_args()
    repo, projeto = Path(opcoes.repo).resolve(), "conferencia-te"
    seguro = False
    try:
        itens = conferir_tudo(repo, projeto, opcoes.com_cache)
        seguro = not any(i["chave"] == "volume_fixo" for i in itens)
    finally:
        remover(repo, projeto, apagar_volumes=seguro)
    falhas = [i for i in itens if not i["ok"]]
    print(f"\n{len(itens) - len(falhas)} de {len(itens)} verificações com OK.")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    principal()
