"""API real, populada, para os testes que falam HTTP por fora do processo."""

import httpx
import pytest

from scripts.popular import popular
from tests.apoio import porta_livre, subir


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    porta_mocks, porta_api = porta_livre(), porta_livre()
    mocks = subir("src.mocks_servico:app", porta_mocks, {}, "/saude")
    servidor = subir(
        "src.app:app",
        porta_api,
        {
            "DATABASE_PATH": str(tmp_path_factory.mktemp("api") / "api.db"),
            "VIACEP_BASE_URL": f"http://127.0.0.1:{porta_mocks}/ws",
        },
        "/saude",
    )
    url = f"http://127.0.0.1:{porta_api}"
    with httpx.Client(base_url=url, timeout=10) as cliente:
        projeto_id = popular(cliente)
    yield url, projeto_id
    for processo in (servidor, mocks):
        processo.terminate()
        processo.wait(timeout=10)
