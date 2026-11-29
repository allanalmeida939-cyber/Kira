"""App Android da Kira (2026-11-07): a Kira usa o celular como braço — ficha do aparelho, TVs do Wi-Fi onde o celular
está e controle remoto por infravermelho (quando o celular tem emissor IR, como os Redmi/Xiaomi).

Fala com o app por POST /api/phone/native (services/phone_api.py -> phone_rpc -> kiraApp.js -> window.KiraAndroid).
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import unicodedata

from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local

# Códigos IR das teclas mais usadas (protocolo NEC na LG, Samsung32 na Samsung)
IR_KEYS = {
    "lg": {"ligar": 0x08, "volume+": 0x02, "volume-": 0x03, "canal+": 0x00, "canal-": 0x01, "mudo": 0x09, "ok": 0x44,
           "cima": 0x40, "baixo": 0x41, "esquerda": 0x07, "direita": 0x06, "voltar": 0x28, "entrada": 0x0B, "inicio": 0x7C},
    "samsung": {"ligar": 0x02, "volume+": 0x07, "volume-": 0x0B, "canal+": 0x12, "canal-": 0x10, "mudo": 0x0F, "ok": 0x68,
                "cima": 0x60, "baixo": 0x61, "esquerda": 0x65, "direita": 0x62, "voltar": 0x58, "entrada": 0x01, "inicio": 0x79},
}
KEY_ALIASES = {"desligar": "ligar", "liga": "ligar", "desliga": "ligar", "power": "ligar", "aumenta volume": "volume+",
               "aumentar volume": "volume+", "sobe volume": "volume+", "abaixa volume": "volume-", "diminuir volume": "volume-",
               "baixa volume": "volume-", "proximo canal": "canal+", "canal anterior": "canal-", "silencio": "mudo",
               "confirmar": "ok", "enter": "ok", "home": "inicio", "menu": "inicio", "fonte": "entrada", "input": "entrada"}


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def _bits(byte: int) -> list[int]:
    out = []
    for i in range(8):  # bit menos significativo primeiro
        out += [560, 1690 if (byte >> i) & 1 else 560]
    return out


def ir_pattern(brand: str, key: str) -> list[int]:
    """Tempos (µs) da tecla: LG = NEC (endereço 0x04), Samsung = Samsung32 (endereço 0x07)."""
    code = IR_KEYS[brand][key]
    if brand == "lg":
        head, data = [9000, 4500], [0x04, 0xFB, code, code ^ 0xFF]
    else:
        head, data = [4500, 4500], [0x07, 0x07, code, code ^ 0xFF]
    times = list(head)
    for byte in data:
        times += _bits(byte)
    return times + [560]


async def _native(method: str, args: dict | None = None, timeout: float = 15.0, **extra) -> dict:
    return await _post_local("/api/phone/native", {"metodo": method, "args": args or {}, "timeout": timeout, **extra},
                             read_timeout=timeout + 5)


class PhoneAppToolsMixin:
    @function_tool(
        name="celular_app",
        description=(
            f"O app Android da Kira no celular do {kira_user_name()} (só funciona com o app aberto). acao: "
            "'ficha' = que celular é (modelo, Android, bateria, sensores como giroscópio, se tem infravermelho) — use para "
            "'que celular é esse', 'analisa meu celular', 'meu celular tem infravermelho?'; "
            "'tvs' = procura TVs no Wi-Fi ONDE O CELULAR ESTÁ (casa do pai, da mãe...) — 'procura TV aqui', 'acha a TV da "
            "casa do meu pai'; 'controle' = aperta uma tecla da TV pelo INFRAVERMELHO do celular (aponte o celular para a "
            "TV): marca = 'lg' ou 'samsung', tecla = ligar, volume+, volume-, canal+, canal-, mudo, ok, cima, baixo, "
            "esquerda, direita, voltar, entrada, inicio; vezes = quantas vezes (ex.: volume 5x). Para a TV LG da casa do "
            f"{kira_user_name()} (no Wi-Fi do PC) continue usando as ferramentas da casa/TV de sempre."
        ),
    )
    async def celular_app(self, acao: str = "ficha", marca: str = "", tecla: str = "", vezes: int = 1) -> str:
        acao = _fold(acao)
        try:
            if acao in {"ficha", "info", "analisar", "aparelho"}:
                r = await _native("deviceInfo", atualizar=True)
            elif acao in {"tvs", "tv", "procurar", "varrer"}:
                r = await _native("scanTvs", timeout=25.0)
            elif acao in {"controle", "ir", "tecla", "infravermelho"}:
                brand = "lg" if "lg" in _fold(marca) else "samsung" if "samsung" in _fold(marca) else ""
                key = KEY_ALIASES.get(_fold(tecla), _fold(tecla).replace(" ", ""))
                if not brand:
                    return "Qual a marca da TV? Por infravermelho eu sei LG e Samsung."
                if key not in IR_KEYS[brand]:
                    return f"Não sei a tecla '{tecla}'. Sei: {', '.join(IR_KEYS[brand])}."
                pattern = ",".join(str(t) for t in ir_pattern(brand, key))
                for _ in range(max(1, min(int(vezes or 1), 15))):
                    r = await _native("irSend", {"frequencia": 38000, "padrao": pattern}, timeout=6.0)
                    if not (r.get("ok") and (r.get("result") or {}).get("ok")):
                        break
            else:
                return "Ação inválida: use ficha, tvs ou controle."
        except Exception as exc:  # noqa: BLE001 - app fechado / rede: a Kira só precisa saber que não deu
            return f"Não consegui falar com o app do celular ({type(exc).__name__})."
        return json.dumps(r, ensure_ascii=False)[:4000]


    @function_tool(
        name="webcam_do_pc",
        description=(
            "Webcam do PC AO VIVO num painel: onde = 'celular' ('deixa eu ver a webcam do PC', 'liga a webcam do PC aqui' "
            "falando pelo celular), 'tv' ('bota o painel da webcam na TV'), 'ambos', ou 'fechar' ('fecha a webcam do PC'). "
            "Só diga que abriu com ok=true."
        ),
    )
    async def webcam_do_pc(self, onde: str = "") -> str:  # vazio = onde a Kira está falando (TV ou celular)
        try:
            r = await _post_local("/api/webcam/ao-vivo", {"onde": onde}, read_timeout=40.0)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui abrir a webcam do PC ({type(exc).__name__})."
        return json.dumps(r, ensure_ascii=False)

    @function_tool(
        name="tela_do_pc_no_celular",
        description=(
            "Mostra a TELA DO PC para o ALAN ver no CELULAR (painel ao vivo, só olhar): 'me mostra a tela do PC', 'mostra "
            "meu monitor 1', 'quero ver o monitor 2', 'mostra os dois monitores', 'mostra meu computador'. monitor = '1', "
            "'2', 'ambos' ou 'fechar'. NÃO é a Kira ver a tela (isso é outra ferramenta e abre a escolha de tela no PC): "
            "quando ele pede para VER o PC pelo celular, use SEMPRE esta. Com a Kira NA TV (ela foi para a TV), abre "
            "na TV ('mostra a tela do PC' = painel da tela do PC na TV); 'na TV' explícito: onde='tv'. "
            "Só diga que abriu com ok=true."
        ),
    )
    async def tela_do_pc_no_celular(self, monitor: str = "1", onde: str = "") -> str:
        # 2026-11-24: a tela principal é onde a Kira está falando; na TV, a tela do PC abre na TV
        try:
            tv = await _post_local("/api/tv/pc-screen", {"monitor": monitor, "so_se_na_tv": str(onde).lower() not in {"tv", "televisao", "televisão"}}, read_timeout=15.0)
            if isinstance(tv, dict) and tv.get("handled") and (tv.get("ok") or str(onde).lower().startswith("tv") or str(monitor).lower() not in {"fechar", "parar", "sair"}):
                return json.dumps(tv, ensure_ascii=False)
        except Exception:  # noqa: BLE001 - segue para o celular
            pass
        try:
            r = await _post_local("/api/phone/pc-screen", {"monitor": monitor}, read_timeout=15.0)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui abrir a tela do PC no celular ({type(exc).__name__})."
        return json.dumps(r, ensure_ascii=False)

    @function_tool(
        name="mexer_no_pc",
        description=(
            f"A Kira usa o MOUSE e o TECLADO do PC por pedido do {kira_user_name()}, olhando o monitor: 'clica no Salvar', 'abre essa "
            "pasta', 'escreve bom dia aí', 'aperta enter', 'desce a página', 'fecha essa janela'. Quando ele está vendo a "
            "tela do PC pelo celular (tela_do_pc_no_celular), o monitor é ESSE (monitor=0 usa o que ele está vendo). "
            "pedido = o que fazer, com o texto exato se for escrever. Um passo por vez: faça, diga o que fez em 1 frase "
            "curta e espere o próximo pedido. Só com pedido explícito dele; nunca por conta própria."
        ),
    )
    async def mexer_no_pc(self, pedido: str, monitor: int = 0) -> str:
        try:
            r = await _post_local("/api/pc/maos", {"pedido": pedido, "monitor": monitor}, read_timeout=45.0)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui mexer no PC agora ({type(exc).__name__})."
        return json.dumps(r, ensure_ascii=False)

    @function_tool(
        name="localizacao",
        description=(
            f"Onde o {kira_user_name()} está, pela localização do app do celular. acao: 'onde' ('onde eu tô?', 'tô em casa?'); "
            "'salvar' = ensina o lugar ATUAL do celular com um nome: 'aqui é minha casa' -> lugar='casa', 'aqui é meu "
            "trabalho' -> lugar='trabalho' (ou outro nome, ex. 'academia'); 'lugares' (os lugares salvos). Com isso, no "
            "WhatsApp ela diz que ele está trabalhando/em casa, e em casa chama pela TV e pelo PC. Nunca fale coordenadas."
        ),
    )
    async def localizacao(self, acao: str = "onde", lugar: str = "") -> str:
        from services import phone_location as loc

        verb = _fold(acao)
        if verb.startswith("salv") or verb.startswith("ensin"):
            r = loc.learn_place(lugar or "casa")
            if not r.get("ok"):
                loc.request_fix()
                return "Pedi a localização ao celular; peça de novo em uns 30 segundos para eu salvar o lugar."
            return f"Salvei: aqui é '{r['lugar']}'." if r.get("ok") else str(r.get("error"))
        if verb.startswith("lugar"):
            names = sorted(loc.places())
            return ("Lugares salvos: " + ", ".join(names) + ".") if names else "Nenhum lugar salvo ainda. Peça: 'aqui é minha casa'."
        w = loc.where()
        if not w.get("lugar"):
            loc.request_fix()
            return "Pedi a localização ao celular agora; pergunte de novo em uns 30 segundos. Não invente onde ele está."
        if w["lugar"] == "fora" and not loc.places():
            return "Tenho a posição do celular, mas nenhum lugar ensinado ainda: peça para ele dizer 'aqui é minha casa' quando estiver lá."
        return f"O {kira_user_name()} está {w['texto']} (localização de {w['idade_min']} min atrás)."


def _find_pc_file(caminho: str):
    """Caminho completo, ou nome/parte do nome procurado em Downloads, Documentos e Área de trabalho (o mais novo)."""
    from pathlib import Path

    raw = str(caminho or "").strip().strip('"')
    direct = Path(raw).expanduser()
    if raw and direct.is_file():
        return direct
    key = _fold(Path(raw).name)
    if not key:
        return None
    home = Path.home()
    best = None
    for folder in (home / "Downloads", home / "Documents", home / "Desktop", home / "OneDrive" / "Documentos", home / "Pictures"):
        if not folder.is_dir():
            continue
        try:
            for item in folder.rglob("*"):
                if item.is_file() and key in _fold(item.name):
                    if best is None or item.stat().st_mtime > best.stat().st_mtime:
                        best = item
        except OSError:
            continue
    return best


class PhoneFileToolsMixin:
    @function_tool(
        name="mandar_para_celular",
        description=(
            f"Manda um arquivo do PC para o CELULAR do {kira_user_name()} (o app baixa sozinho em Downloads/Kira): 'me manda aquele PDF "
            "do boleto no celular', 'joga essa foto pro meu celular'. caminho = caminho completo ou parte do nome (ela "
            "procura em Downloads, Documentos, Área de trabalho e Imagens e pega o mais recente). Para mandar a OUTRA "
            "pessoa use o WhatsApp. O contrário (celular -> PC) ele faz pelo 'Compartilhar > Kira' no celular: cai em "
            "Downloads/Kira do celular."
        ),
    )
    async def mandar_para_celular(self, caminho: str) -> str:
        import asyncio as _asyncio
        file = await _asyncio.to_thread(_find_pc_file, caminho)
        if file is None:
            return f"Não achei '{caminho}' no PC. Peça o nome ou o caminho."
        try:
            r = await _post_local("/api/phone/send-file", {"caminho": str(file)}, read_timeout=15.0)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui mandar agora ({type(exc).__name__})."
        return json.dumps(r, ensure_ascii=False)

    @function_tool(
        name="notificacoes_celular",
        description=(
            f"Notificações dos outros apps do celular do {kira_user_name()} (banco, entregas, e-mail, apps). Use quando ele perguntar: "
            "'o que chegou no celular?', 'chegou o Pix?', 'tem notificação do Mercado Livre?'. filtro = palavra ou app; "
            "importantes=true só dinheiro/entrega/código/ligação. Código de segurança: diga que chegou, NUNCA leia o "
            "código em voz alta a não ser que ele peça. As importantes ela já avisa sozinha; as outras só quando ele pedir."
        ),
    )
    async def notificacoes_celular(self, filtro: str = "", quantas: int = 8, importantes: bool = False) -> str:
        try:
            r = await _post_local("/api/phone/notifications/list", {"filtro": filtro, "quantas": quantas, "importantes": importantes},
                                  read_timeout=8.0)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui ler agora ({type(exc).__name__})."
        if not r.get("itens"):
            return "Nenhuma notificação guardada" + (f" com '{filtro}'" if filtro else "") + " (o app precisa da permissão de notificações)."
        return json.dumps(r, ensure_ascii=False)[:4000]


__all__ = ["PhoneAppToolsMixin", "PhoneFileToolsMixin", "ir_pattern"]
