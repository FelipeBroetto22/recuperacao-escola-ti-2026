"""Compara três montagens de contexto para a mesma tarefa (item F).

Uso: docker compose run --rm testes python scripts/contar_tokens.py
Tokens = caracteres ÷ 4, arredondado para cima. Preços e execuções vêm de variante/te.json.
"""

import json
import math
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

TAREFA = (
    "Adicione a rota GET /projetos/{id}/voluntarios à API. Ela devolve, para as atividades concluídas do "
    "projeto, cada voluntário com a quantidade de atividades e o total de horas realizadas em centésimos, "
    "ordenados por horas (maior primeiro) e depois por nome, com limite de itens. Projeto inexistente "
    "responde 404 no formato de erro da API. Escreva os testes antes e atualize o contrato.\n"
)

REFERENCIADOS = [
    "src/app.py",
    "src/regras.py",
    "tests/app/test_atividades.py",
    "docs/openapi.yaml",
    "variante/te.json",
]

REGRAS_E_SKILL = ["AGENTS.md", ".agents/skills/endpoint-de-leitura/SKILL.md"]

PASTAS_IGNORADAS = {".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache", "node_modules"}
SUFIXOS_IGNORADOS = (".db", ".db-wal", ".db-shm", ".pyc")


def ler_texto(caminho: Path) -> str | None:
    """Conteúdo do arquivo, ou None se não for texto."""
    dados = caminho.read_bytes()
    if b"\0" in dados:
        return None
    try:
        return dados.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


def todos_os_arquivos(raiz: Path) -> list[str]:
    achados = []
    for pasta, subpastas, arquivos in os.walk(raiz):
        subpastas[:] = sorted(s for s in subpastas if s not in PASTAS_IGNORADAS)
        for nome in sorted(arquivos):
            # .env guarda segredo e nunca pode ir para um contexto
            if nome.endswith(SUFIXOS_IGNORADOS) or (nome.startswith(".env") and nome != ".env.example"):
                continue
            caminho = Path(pasta) / nome
            if ler_texto(caminho) is not None:
                achados.append(caminho.relative_to(raiz).as_posix())
    return achados


def montar(arquivos: list[str], raiz: Path = RAIZ) -> str:
    partes = [TAREFA]
    for relativo in arquivos:
        partes.append(f"\n### {relativo}\n{ler_texto(raiz / relativo)}")
    return "".join(partes)


def estimar_tokens(texto: str) -> int:
    return math.ceil(len(texto) / 4)


def comparar(raiz: Path = RAIZ) -> list[dict]:
    precos = json.loads((raiz / "variante" / "te.json").read_text(encoding="utf-8"))
    montagens = [
        ("1. todos os arquivos de texto", todos_os_arquivos(raiz)),
        ("2. somente os referenciados", REFERENCIADOS),
        ("3. AGENTS.md + Skill + referenciados", REGRAS_E_SKILL + REFERENCIADOS),
    ]
    resultado = []
    for nome, arquivos in montagens:
        tokens = estimar_tokens(montar(arquivos, raiz))
        por_execucao = tokens * precos["preco_entrada_usd_milhao"] / 1_000_000
        resultado.append(
            {
                "montagem": nome,
                "arquivos": len(arquivos),
                "tokens": tokens,
                "usd_por_execucao": por_execucao,
                "usd_por_mes": por_execucao * precos["execucoes_por_mes"],
                "execucoes_por_mes": precos["execucoes_por_mes"],
            }
        )
    return resultado


def main() -> None:
    linhas = comparar()
    print(f"Tarefa: {TAREFA}")
    print(f"Referenciados: {', '.join(REFERENCIADOS)}\n")
    print(f"{'montagem':<40}{'arquivos':>9}{'tokens':>10}{'US$/execução':>15}{'US$/mês':>11}")
    for l in linhas:
        print(
            f"{l['montagem']:<40}{l['arquivos']:>9}{l['tokens']:>10}"
            f"{l['usd_por_execucao']:>15.6f}{l['usd_por_mes']:>11.2f}"
        )
    print(f"\nCusto de entrada apenas; {linhas[0]['execucoes_por_mes']} execuções por mês.")


if __name__ == "__main__":
    main()
