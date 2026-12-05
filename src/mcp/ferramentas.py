"""As três ferramentas: descrição, inputSchema, validação e chamada à API.

O mesmo inputSchema anunciado em tools/list é o que valida os argumentos, antes de
qualquer requisição. O que JSON Schema não expressa (inteiro "de verdade" e data
com fuso) é conferido logo em seguida.
"""

from jsonschema import Draft202012Validator

from src.mcp import cliente_api
from src.regras import carregar_variante, normalizar_instante_iso

HORAS_MAXIMO = int(carregar_variante()["HORAS_LIMITE_ATIVIDADE"]) * 100
ID = {"type": "integer", "minimum": 1, "maximum": 2**63 - 1}
# pelo menos 3 caracteres depois de tirar os espaços das pontas
TEXTO_UTIL = r"^\s*\S[\s\S]+\S\s*$"


def _esquema(propriedades: dict) -> dict:
    return {
        "type": "object",
        "properties": propriedades,
        "required": list(propriedades),
        "additionalProperties": False,
    }


FERRAMENTAS = {
    "consultar_parceiro": {
        "descricao": (
            "Somente leitura: não altera dados. Devolve o cadastro de um parceiro. "
            "Use quando precisar de nome, contato ou endereço de um parceiro cujo id você já tem."
        ),
        "esquema": _esquema({"id": {**ID, "description": "Id do parceiro"}}),
    },
    "relatorio_projeto": {
        "descricao": (
            "Somente leitura: não altera dados. Devolve o relatório consolidado de um projeto "
            "(situação, contagem de atividades e horas). Use para acompanhar ou analisar o andamento."
        ),
        "esquema": _esquema({"projeto_id": {**ID, "description": "Id do projeto"}}),
    },
    "registrar_atividade": {
        "descricao": (
            "ESCRITA: cria uma atividade nova no projeto e grava no banco. Use somente quando a pessoa "
            "usuária pedir explicitamente para registrar uma atividade; não use para consultar ou analisar. "
            "Repetir a mesma chave_idempotencia com os mesmos dados não cria duplicata."
        ),
        "esquema": _esquema(
            {
                "projeto_id": {**ID, "description": "Id do projeto (rascunho ou ativo)"},
                "titulo": {"type": "string", "minLength": 3, "maxLength": 120, "pattern": TEXTO_UTIL},
                "inicio": {
                    "type": "string",
                    "minLength": 10,
                    "maxLength": 64,
                    "format": "date-time",
                    "description": "ISO-8601 com fuso, ex.: 2026-12-20T09:00:00-03:00",
                },
                "voluntario": {"type": "string", "minLength": 3, "maxLength": 100, "pattern": TEXTO_UTIL},
                "horas_previstas_centesimos": {
                    "type": "integer",
                    "minimum": 25,
                    "maximum": HORAS_MAXIMO,
                    "multipleOf": 25,
                    "description": "Horas em centésimos: 150 = 1h30",
                },
                "chave_idempotencia": {
                    "type": "string",
                    "minLength": 8,
                    "maxLength": 100,
                    "pattern": "^[!-~]+$",
                    "description": "Identificador único desta operação, sem espaços nem acentos",
                },
            }
        ),
    },
}


def validar(nome: str, argumentos: dict) -> list[str]:
    esquema = FERRAMENTAS[nome]["esquema"]
    erros = [
        f"{'.'.join(map(str, e.path)) or 'argumentos'}: {e.message}"
        for e in Draft202012Validator(esquema).iter_errors(argumentos)
    ]
    if erros:
        return erros
    for campo, regra in esquema["properties"].items():
        # JSON Schema aceita 1.0 como inteiro; a API não
        if regra["type"] == "integer" and type(argumentos[campo]) is not int:
            erros.append(f"{campo}: precisa ser um número inteiro")
    if "inicio" in esquema["properties"]:
        try:
            normalizar_instante_iso(argumentos["inicio"])
        except (ValueError, OverflowError) as exc:  # datas nos limites do calendário
            erros.append(f"inicio: {exc}")
    return erros


def executar(nome: str, argumentos: dict) -> tuple[bool, dict]:
    """Devolve (sucesso, corpo). Argumento inválido não gera requisição."""
    if nome not in FERRAMENTAS:
        return False, {"code": "ferramenta_desconhecida", "detail": f"Não existe a ferramenta {nome}"}
    erros = validar(nome, argumentos)
    if erros:
        return False, {"code": "argumentos_invalidos", "errors": erros}
    if nome == "consultar_parceiro":
        return cliente_api.requisitar("GET", f"/parceiros/{argumentos['id']}")
    if nome == "relatorio_projeto":
        return cliente_api.requisitar("GET", f"/projetos/{argumentos['projeto_id']}/relatorio")
    corpo = {c: argumentos[c] for c in ("titulo", "inicio", "voluntario", "horas_previstas_centesimos")}
    return cliente_api.requisitar(
        "POST",
        f"/projetos/{argumentos['projeto_id']}/atividades",
        json=corpo,
        headers={"Idempotency-Key": argumentos["chave_idempotencia"]},
    )
