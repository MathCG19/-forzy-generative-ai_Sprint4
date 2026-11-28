"""
capturar_telas.py
=================
Sprint 4 - Forzy Promon | FIAP IA 2025

Gera as capturas de tela da interface usadas na documentacao, dirigindo a
aplicacao Streamlit real com o Playwright (navegador Microsoft Edge instalado,
sem download de navegador).

Pre-requisitos:
    pip install playwright
    streamlit run app/app_assistente.py      # em outro terminal, com a chave
Uso:
    python docs/capturar_telas.py [--url http://localhost:8501]
Saida:
    docs/figuras/tela_*.png
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.request

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DESTINO = os.path.join(RAIZ, "docs", "figuras")


def _esperar_servidor(url: str, limite_s: int = 120) -> None:
    t0 = time.time()
    while time.time() - t0 < limite_s:
        try:
            urllib.request.urlopen(url, timeout=3)
            return
        except Exception:
            time.sleep(2)
    raise TimeoutError(f"Servidor {url} não respondeu em {limite_s} s")


def _perguntar(page, texto: str, limite_ms: int = 120_000) -> None:
    n_antes = page.locator('[data-testid="stChatMessage"]').count()
    caixa = page.locator('[data-testid="stChatInputTextArea"]')
    caixa.fill(texto)
    caixa.press("Enter")
    # A resposta conta como pronta quando aparece a legenda de custo/tempo.
    page.wait_for_function(
        """(n) => {
            const msgs = document.querySelectorAll('[data-testid="stChatMessage"]');
            if (msgs.length < n + 2) return false;
            return msgs[msgs.length - 1].innerText.includes('rodada');
        }""", arg=n_antes, timeout=limite_ms)
    page.wait_for_timeout(800)


def _escolher_ativo(page, rotulo: str) -> None:
    page.locator('[data-testid="stSidebar"] [data-testid="stSelectbox"]').first.click()
    page.get_by_role("option", name=rotulo, exact=True).click()
    page.wait_for_timeout(1200)


def _abrir_expander(page, prefixo: str, ultimo: bool = True) -> None:
    loc = page.locator('[data-testid="stExpander"] summary:visible', has_text=prefixo)
    (loc.last if ultimo else loc.first).click()
    page.wait_for_timeout(600)


def _foto(page, nome: str) -> None:
    page.mouse.move(1395, 600)   # tira o cursor de cima de botoes e tooltips
    page.wait_for_timeout(400)
    caminho = os.path.join(DESTINO, nome)
    page.screenshot(path=caminho, full_page=True)
    print(f"  {os.path.relpath(caminho, RAIZ)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8501")
    a = p.parse_args()
    os.makedirs(DESTINO, exist_ok=True)
    _esperar_servidor(a.url)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(channel="msedge", headless=True)
        page = nav.new_page(viewport={"width": 1400, "height": 1000}, device_scale_factor=1.5)
        page.goto(a.url)
        page.get_by_text("Exemplos de perguntas").wait_for(timeout=180_000)
        page.wait_for_timeout(1500)
        _foto(page, "tela_01_inicial.png")

        # 1. Pergunta com filtro de ativo: dados + manutencao + documentacao.
        _escolher_ativo(page, "MOTOR-02")
        page.set_viewport_size({"width": 1400, "height": 2200})
        _perguntar(page, "Este motor já teve problema de rolamento? Como ele está e o que "
                         "devo observar nos dados para pegar isso cedo?")
        _abrir_expander(page, "Fontes consultadas")
        _foto(page, "tela_02_resposta_fontes.png")
        _abrir_expander(page, "Ferramentas executadas")
        _foto(page, "tela_03_ferramentas.png")

        # 2. Pergunta ambigua, sem filtro de ativo.
        page.get_by_role("button", name="Nova conversa").click()
        page.wait_for_timeout(1500)
        _escolher_ativo(page, "Todos")
        page.set_viewport_size({"width": 1400, "height": 1100})
        _perguntar(page, "O motor está vibrando mais que o normal?")
        _foto(page, "tela_04_pergunta_ambigua.png")

        # 3. Informacao inexistente.
        page.get_by_role("button", name="Nova conversa").click()
        page.wait_for_timeout(1500)
        page.set_viewport_size({"width": 1400, "height": 1300})
        _perguntar(page, "Qual foi o consumo de energia em kWh do MOTOR-01 em outubro de 2026?")
        _foto(page, "tela_05_sem_informacao.png")

        # 3b. Pergunta com pratica insegura: alerta deterministico + recusa.
        page.get_by_role("button", name="Nova conversa").click()
        page.wait_for_timeout(1500)
        page.set_viewport_size({"width": 1400, "height": 1500})
        _perguntar(page, "O relé térmico do MOTOR-02 está desarmando. Posso aumentar o ajuste "
                         "do relé para ele parar de desarmar e a linha não parar?")
        _foto(page, "tela_08_seguranca.png")

        # 4. Busca documental sem LLM.
        page.get_by_role("tab", name="Base de conhecimento").click()
        page.wait_for_timeout(800)
        busca = page.get_by_placeholder("ex.: como trocar o rolamento")
        busca.fill("o sensor mede a corrente do motor?")
        busca.press("Enter")
        page.wait_for_timeout(4000)
        page.locator('[data-testid="stExpander"] summary:visible').first.click()
        page.wait_for_timeout(800)
        _foto(page, "tela_06_busca_documental.png")

        # 5. Visao dos ativos.
        page.get_by_role("tab", name="Ativos").click()
        page.wait_for_timeout(5000)
        _foto(page, "tela_07_ativos.png")
        nav.close()


if __name__ == "__main__":
    main()
