"""Servidor MCP em stdio, com o SDK oficial: python -m src.mcp.servidor

stdout é só do protocolo; logs vão para stderr.

O SDK cancela o que ainda está em andamento quando a entrada acaba (responde
"Connection closed"). Como as mensagens podem chegar todas de uma vez, por um pipe,
`servir` entrega uma requisição por vez: só lê a próxima depois de enviar a resposta.
Assim o fim da entrada só chega ao SDK quando não há nada pendente, e as chamadas
são executadas na ordem em que foram escritas. Ver docs/adr/ADR-07-servidor-mcp.md.
"""

import json
import logging
import sys

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from src.mcp import ferramentas

logger = logging.getLogger("conecta.mcp")


async def listar_ferramentas(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(
        tools=[
            types.Tool(name=nome, description=f["descricao"], input_schema=f["esquema"])
            for nome, f in ferramentas.FERRAMENTAS.items()
        ]
    )


async def chamar_ferramenta(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    sucesso, corpo = await anyio.to_thread.run_sync(ferramentas.executar, params.name, params.arguments or {})
    logger.info("ferramenta=%s sucesso=%s code=%s", params.name, sucesso, None if sucesso else corpo.get("code"))
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(corpo, ensure_ascii=False))],
        is_error=not sucesso,
    )


async def servir(servidor: Server, entrada, saida) -> None:
    para_servidor, leitura = anyio.create_memory_object_stream(0)
    escrita, do_servidor = anyio.create_memory_object_stream(0)
    pendente: dict = {}

    async def repassar_entrada():
        async with para_servidor:
            async for item in entrada:
                mensagem = getattr(item, "message", None)
                if isinstance(mensagem, types.JSONRPCRequest):
                    pendente["id"], pendente["respondida"] = mensagem.id, anyio.Event()
                    await para_servidor.send(item)
                    await pendente["respondida"].wait()
                else:
                    await para_servidor.send(item)

    async def repassar_saida():
        async with saida:
            async for item in do_servidor:
                await saida.send(item)
                if isinstance(item.message, (types.JSONRPCResponse, types.JSONRPCError)):
                    if item.message.id == pendente.get("id"):
                        pendente["respondida"].set()

    async with anyio.create_task_group() as grupo:
        grupo.start_soon(repassar_entrada)
        grupo.start_soon(repassar_saida)
        await servidor.run(leitura, escrita, servidor.create_initialization_options())


async def principal() -> None:
    servidor = Server(
        "conecta-comunidade",
        version="1.0.0",
        on_list_tools=listar_ferramentas,
        on_call_tool=chamar_ferramenta,
    )
    async with stdio_server() as (entrada, saida):
        await servir(servidor, entrada, saida)


if __name__ == "__main__":
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    anyio.run(principal)
