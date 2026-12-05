"""Provedores do modelo, em estilo funcional: cada um é uma função, escolhida num mapa.

Assinatura comum: (system, mensagens, ferramentas) -> dict com
`texto`, `chamadas` ([{nome, argumentos, id?}]), `tokens_entrada`, `tokens_saida`
e, opcionalmente, `bruto` (conteúdo original a devolver ao modelo).

Mensagens (formato neutro):
  {"papel": "usuario", "texto": ...}
  {"papel": "modelo", "texto": ..., "chamadas": [...], "bruto": ...}
  {"papel": "ferramenta", "nome": ..., "resultado": {...}, "id": ...}
"""

import json
import math
import os
import re

import httpx

URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
MODELO_GEMINI_PADRAO = "gemini-3.5-flash-lite"


class ErroProvedor(Exception):
    pass


def estimar_tokens(texto: str) -> int:
    """Regra do simulado: caracteres ÷ 4, arredondado para cima."""
    return math.ceil(len(texto) / 4)


def _serializar(valor) -> str:
    return json.dumps(valor, ensure_ascii=False)


def _classificar(relatorio: dict) -> tuple[str, str]:
    planejadas = relatorio["atividades_planejadas"]
    concluidas = relatorio["atividades_concluidas"]
    canceladas = relatorio["atividades_canceladas"]
    total = planejadas + concluidas + canceladas
    numeros = f"{concluidas} concluídas, {planejadas} planejadas e {canceladas} canceladas"
    if total == 0 or canceladas * 3 >= total:
        return "alto", f"Sem execução consistente: {numeros}."
    if planejadas >= concluidas or relatorio["horas_realizadas_centesimos"] > relatorio["horas_previstas_centesimos"]:
        return "medio", f"Ainda há trabalho em aberto ou horas acima do previsto: {numeros}."
    return "baixo", f"A maior parte foi executada: {numeros}."


def responder_simulado(system: str, mensagens: list, ferramentas: list) -> dict:
    """Determinístico e sem rede: pede o relatório e depois o classifica por regra fixa."""
    resultados = [m for m in mensagens if m["papel"] == "ferramenta"]
    projeto_id = int(re.search(r"projeto_id: (\d+)", mensagens[0]["texto"]).group(1))
    texto, chamadas = None, []
    if not resultados:
        chamadas = [{"nome": "relatorio_projeto", "argumentos": {"projeto_id": projeto_id}}]
    elif "atividades_concluidas" not in resultados[-1]["resultado"]:
        texto = "Não foi possível obter o relatório."
    else:
        relatorio = resultados[-1]["resultado"]
        risco, justificativa = _classificar(relatorio)
        texto = _serializar(
            {
                "projeto_id": projeto_id,
                "resumo": f"Projeto {projeto_id} em situação '{relatorio['status']}'.",
                "risco": risco,
                "justificativa": justificativa,
            }
        )
    return {
        "texto": texto,
        "chamadas": chamadas,
        "tokens_entrada": estimar_tokens(system + _serializar(mensagens) + _serializar(ferramentas)),
        "tokens_saida": estimar_tokens(texto if texto is not None else _serializar(chamadas)),
    }


def _conteudos_gemini(mensagens: list) -> list:
    conteudos = []
    anterior = None
    for m in mensagens:
        if m["papel"] == "usuario":
            conteudos.append({"role": "user", "parts": [{"text": m["texto"]}]})
        elif m["papel"] == "modelo":
            # o conteúdo original volta sem alteração (preserva thoughtSignature)
            conteudos.append(m.get("bruto") or {"role": "model", "parts": [{"text": m["texto"] or ""}]})
        else:
            resposta = {"name": m["nome"], "response": m["resultado"]}
            if m.get("id"):
                resposta = {"id": m["id"], **resposta}
            # respostas de ferramentas seguidas vão no mesmo conteúdo
            if anterior == "ferramenta":
                conteudos[-1]["parts"].append({"functionResponse": resposta})
            else:
                conteudos.append({"role": "user", "parts": [{"functionResponse": resposta}]})
        anterior = m["papel"]
    return conteudos


def responder_gemini(system: str, mensagens: list, ferramentas: list) -> dict:
    """API generateContent do Gemini. A chave vem de GEMINI_API_KEY e vai só no cabeçalho."""
    chave = os.environ.get("GEMINI_API_KEY", "").strip()
    if not chave:
        raise ErroProvedor("defina GEMINI_API_KEY no .env para usar o provedor gemini")
    corpo = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": _conteudos_gemini(mensagens),
        "tools": [
            {
                "functionDeclarations": [
                    {"name": f["nome"], "description": f["descricao"], "parametersJsonSchema": f["esquema"]}
                    for f in ferramentas
                ]
            }
        ],
    }
    modelo = os.environ.get("GEMINI_MODEL", "").strip() or MODELO_GEMINI_PADRAO
    try:
        resposta = httpx.post(
            URL_GEMINI.format(modelo=modelo), json=corpo, headers={"x-goog-api-key": chave}, timeout=60.0
        )
        if resposta.status_code != 200:
            raise ErroProvedor(f"Gemini respondeu HTTP {resposta.status_code}")
        dados = resposta.json()
        conteudo = dados["candidates"][0]["content"]
        partes = conteudo["parts"]
        chamadas = []
        for parte in partes:
            if "functionCall" in parte:
                pedido = parte["functionCall"]
                chamada = {"nome": str(pedido["name"]), "argumentos": pedido.get("args") or {}}
                if pedido.get("id"):
                    chamada["id"] = pedido["id"]
                chamadas.append(chamada)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise ErroProvedor(f"falha ao falar com o Gemini: {type(exc).__name__}") from exc

    texto = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
    # modelos costumam embrulhar o JSON em ```; tira só a cerca, o schema valida o resto
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    uso = dados.get("usageMetadata", {})
    return {
        "texto": texto or None,
        "chamadas": chamadas,
        "bruto": conteudo,
        "tokens_entrada": uso.get("promptTokenCount", 0),
        "tokens_saida": uso.get("candidatesTokenCount", 0) + uso.get("thoughtsTokenCount", 0),
    }


PROVEDORES = {"simulado": responder_simulado, "gemini": responder_gemini}
