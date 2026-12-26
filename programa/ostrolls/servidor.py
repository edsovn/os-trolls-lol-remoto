"""Servidor local do Os Trolls - LoL Remoto: a página de controle para o celular e a ponte com o cliente do LoL.

Só atende a rede local. O celular entra pelo QR code (que leva o código de acesso) e fica liberado por cookie.
"""
import hmac
import ipaddress
import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlparse

from .config import CONFIG, PASTA_WEB, salvar_config
from .lcu import lcu

ARQ_PAGINA = os.path.join(PASTA_WEB, "index.html")
# arquivos da página: rota -> (arquivo, tipo)
ESTATICOS = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
    "/icones/icone-192.png": ("icones/icone-192.png", "image/png"),
    "/icones/icone-512.png": ("icones/icone-512.png", "image/png"),
    "/icones/icone-mascara-512.png": ("icones/icone-mascara-512.png", "image/png"),
    "/icones/apple-180.png": ("icones/apple-180.png", "image/png"),
}
_cache = {"campeoes": None, "icones": {}, "filas": None, "assets": {}, "perks": None, "nomes": {}}
_trava_cache = threading.Lock()
_geracao_cache = [None]
ao_pedir_janela = None  # a interface registra aqui a função que mostra a janela
ao_pedir_saida = None  # e aqui a que fecha o programa (pedido da desinstalação)
LIMITE_ASSETS = 40 * 1024 * 1024  # imagens guardadas na memória (skins, ícones, itens)


def validar_cache():
    """Cliente reaberto (atualização com campeão novo, outra conta): esquece o que veio do cliente anterior.
    O resultado da última partida fica."""
    if _geracao_cache[0] == lcu.geracao:
        return
    with _trava_cache:
        _geracao_cache[0] = lcu.geracao
        for chave in ("campeoes", "filas", "perks", "lanes", "itens", "alias"):
            _cache[chave] = None
        for chave in ("icones", "assets", "nomes"):
            _cache[chave] = {}
        _cache["bytes_assets"] = 0

POSICOES = {"TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "FILL", "UNSELECTED"}
PERSONALIZADA = 3100


# sem o queueId o cliente recusa com INVALID_LOBBY
SALA_PERSONALIZADA = {
    "customGameLobby": {
        "configuration": {"gameMode": "CLASSIC", "gameMutator": "", "gameServerRegion": "", "mapId": 11,
                          "mutators": {"id": 1}, "spectatorPolicy": "AllAllowed", "teamSize": 5},
        "lobbyName": "Os Trolls",
    },
    "isCustom": True,
    "queueId": PERSONALIZADA,
}


def campeoes():
    """Lista {id: nome} de todos os campeões (cache por sessão do cliente)."""
    with _trava_cache:
        if _cache["campeoes"]:
            return _cache["campeoes"]
    dados = lcu.get("/lol-game-data/assets/v1/champion-summary.json")
    if not dados:
        return {}
    mapa = {c["id"]: c["name"] for c in dados if c.get("id", -1) > 0}
    with _trava_cache:
        _cache["campeoes"] = mapa
    return mapa


# respostas do cliente que aparecem quando a tela do celular ficou para trás (a fase já mudou)
ERROS_CLIENTE = {
    "not attached to a matchmaking queue": "A partida encontrada já não está esperando resposta.",
    "no active delegate": "A seleção de campeões já terminou.",
    "no active champ select": "A seleção de campeões já terminou.",
    "lobby_not_found": "Você não está numa sala agora.",
    "lobby not found": "Você não está numa sala agora.",
    "invalid_lobby": "Essa sala não pode ser criada agora.",
    "gatekeeper": "A Riot bloqueou a fila por enquanto (penalidade ou fila fechada).",
}


def traduz_erro(msg):
    if not msg:
        return ""
    baixo = msg.lower()
    for chave, texto in ERROS_CLIENTE.items():
        if chave in baixo:
            return texto
    return f"O cliente recusou: {msg}"


def nome_jogador(puuid=None, summoner_id=None):
    """Riot ID (sem a tag) de um jogador; o cliente atual não manda mais o nome em lobby/convites."""
    chave = puuid or summoner_id
    if not chave:
        return ""
    with _trava_cache:
        if chave in _cache["nomes"]:
            return _cache["nomes"][chave]
    if puuid:
        dados = lcu.get(f"/lol-summoner/v2/summoners/puuid/{quote(puuid, safe='')}")
    else:
        dados = lcu.get(f"/lol-summoner/v1/summoners/{int(summoner_id)}")
    nome = (dados or {}).get("gameName") or ""
    if nome:
        with _trava_cache:
            _cache["nomes"][chave] = nome
    return nome


def nomes_filas():
    with _trava_cache:
        if _cache["filas"]:
            return _cache["filas"]
    dados = lcu.get("/lol-game-queues/v1/queues")
    if not dados:
        return {}
    mapa = {q["id"]: q.get("description") or q.get("name") or "" for q in dados}
    with _trava_cache:
        _cache["filas"] = mapa
    return mapa


def tempo_restante(timer):
    """O cliente só atualiza o tempo da fase quando algo muda na seleção: desconta o que passou desde então
    (internalNowInEpochMs é o relógio deste PC no momento da foto)."""
    restante = timer.get("adjustedTimeLeftInPhase") or 0
    foto = timer.get("internalNowInEpochMs") or 0
    if foto and not timer.get("isInfinite"):
        restante -= max(0, time.time() * 1000 - foto)
    return max(0, int(restante))


def resumo_selecao():
    s = lcu.get("/lol-champ-select/v1/session")
    if not s:
        return None
    eu = s.get("localPlayerCellId")
    aliados = {m["cellId"] for m in s.get("myTeam", [])}
    minha_acao = None
    bans = {"aliados": [], "inimigos": []}
    agindo = {}  # cellId -> "pick"/"ban" de quem está escolhendo ou banindo agora (os dois times)
    # banidos e já escolhidos: o cliente continua mandando esses em pickable-champion-ids, mas recusa
    # (calado) marcar um deles; a lista do celular os tira
    indisponiveis = set()
    for grupo in s.get("actions", []):
        for a in grupo:
            if a.get("completed") and a.get("type") in ("pick", "ban") and (a.get("championId") or 0) > 0:
                indisponiveis.add(a["championId"])
            if a.get("isInProgress") and not a.get("completed") and a.get("type") in ("pick", "ban"):
                agindo[a.get("actorCellId")] = a["type"]
            if a.get("type") == "ban" and a.get("completed") and a.get("championId"):
                lado = "aliados" if a.get("actorCellId") in aliados else "inimigos"
                bans[lado].append(a["championId"])
            if (a.get("actorCellId") == eu and not a.get("completed")
                    and a.get("isInProgress") and a.get("type") in ("pick", "ban")):
                minha_acao = {"id": a["id"], "tipo": a["type"], "campeao": a.get("championId") or 0}
    timer = s.get("timer") or {}
    if timer.get("phase") == "PLANNING":
        # no planejamento o cliente já marca o ban "em andamento", mas ainda não dá para banir:
        # é a hora de declarar o campeão, que é a escolha (sem confirmar) na ação de pick
        pick = next((a for g in s.get("actions", []) for a in g
                     if a.get("actorCellId") == eu and a.get("type") == "pick" and not a.get("completed")), None)
        minha_acao = {"id": pick["id"], "tipo": "intencao", "campeao": pick.get("championId") or 0} if pick else None

    def time_(lista, aliado):
        return [{
            "cell": m.get("cellId"),
            "campeao": m.get("championId") or 0,
            "intencao": m.get("championPickIntent") or 0,
            "posicao": (m.get("assignedPosition") or "").upper(),
            # inimigo: só o que o cliente mostra (na ranqueada os nomes ficam ocultos)
            "nome": m.get("gameName") or (nome_jogador(m.get("puuid"), m.get("summonerId")) if aliado else ""),
            "eu": m.get("cellId") == eu,
            # no planejamento ninguém escolhe de verdade: o cliente só marca o ban como em andamento
            "agindo": agindo.get(m.get("cellId"), "") if (s.get("timer") or {}).get("phase") == "BAN_PICK" else "",
        } for m in lista]

    guardar_ultimos(s, eu)
    meu = next((m for m in s.get("myTeam", []) if m.get("cellId") == eu), {})
    bench = s.get("benchChampions")
    if bench is None:
        bench = [{"championId": c} for c in s.get("benchChampionIds") or []]
    return {
        "fase": timer.get("phase"),
        "restante_ms": tempo_restante(timer),
        "minha_acao": minha_acao,
        "meu_time": time_(s.get("myTeam", []), True),
        "time_inimigo": time_(s.get("theirTeam", []), False),
        "bans": bans,
        "indisponiveis": sorted(indisponiveis | {m.get("championId") for m in s.get("myTeam", []) + s.get("theirTeam", [])
                                                 if (m.get("championId") or 0) > 0 and m.get("cellId") != eu}),
        "feiticos": [meu.get("spell1Id") or 0, meu.get("spell2Id") or 0],
        "skin": meu.get("selectedSkinId") or 0,
        "pode_skin": s.get("allowSkinSelection", True) and bool(meu.get("championId")),
        "banco": [b.get("championId") for b in bench if b.get("championId")] if s.get("benchEnabled") else None,
        # ARAM: o modo permite rolar (allowRerolling), mas só rola quem tem rolagem guardada
        "pode_rolar": bool(s.get("allowRerolling")),
        "rolagens": s.get("rerollsRemaining") or 0,
        # ARAM: Desordem e afins: no começo o jogador escolhe entre poucos cards de campeão
        "cards": (lcu.get("/lol-lobby-team-builder/champ-select/v1/subset-champion-list") or [])
        if s.get("allowSubsetChampionPicks") else [],
        "trocas": trocas_selecao(s, eu),
    }


def guardar_ultimos(s, eu):
    """Lembra o último ban e a última escolha confirmados (pelo celular ou no próprio cliente): na próxima
    seleção eles já vêm marcados. ARAM e Todos Aleatórios ficam de fora (o campeão é sorteado)."""
    if s.get("benchEnabled") or s.get("allowRerolling") or s.get("allowSubsetChampionPicks"):
        return
    ultimos = dict(CONFIG.get("ultimos") or {})
    mudou = False
    for grupo in s.get("actions", []):
        for a in grupo:
            if (a.get("actorCellId") == eu and a.get("completed") and a.get("type") in ("pick", "ban")
                    and (a.get("championId") or 0) > 0 and ultimos.get(a["type"]) != a["championId"]):
                ultimos[a["type"]] = a["championId"]
                mudou = True
    if mudou:
        CONFIG["ultimos"] = ultimos
        salvar_config(CONFIG)


ROTAS_CLIENTE = {"top": "TOP", "jungle": "JUNGLE", "middle": "MIDDLE", "mid": "MIDDLE", "bottom": "BOTTOM",
                 "bot": "BOTTOM", "adc": "BOTTOM", "support": "UTILITY", "utility": "UTILITY"}


def favoritos_rota():
    """Favoritos por rota que o jogador marcou no próprio cliente (estrela na seleção): {"JUNGLE": [234], ...}."""
    dados = (lcu.get("/lol-settings/v2/account/LCUPreferences/lol-champ-select") or {}).get("data") or {}
    saida = {}
    for rota, ids in (dados.get("favorites") or {}).items():
        pos = ROTAS_CLIENTE.get(str(rota).lower())
        if pos and isinstance(ids, list):
            saida.setdefault(pos, []).extend(i for i in ids if isinstance(i, int) and i > 0)
    return saida


TIPOS_TROCA = {"campeao": "champion-swaps", "ordem": "pick-order-swaps", "posicao": "position-swaps"}


def trocas_selecao(s, eu):
    """Trocas possíveis ou pendentes com aliados: [{tipo, id, cell, estado}]."""
    saida = []
    # campeão já travado (championId só vem depois de confirmar; a intenção fica em championPickIntent)
    travado = {m.get("cellId"): bool(m.get("championId")) for m in s.get("myTeam", [])}
    chaves_sessao = {"campeao": "trades", "ordem": "pickOrderSwaps", "posicao": "positionSwaps"}
    for tipo, rota in TIPOS_TROCA.items():
        lista = s.get(chaves_sessao[tipo])
        if lista is None:
            lista = lcu.get(f"/lol-champ-select/v1/session/{rota}") or []
        for t in lista:
            estado_t = (t.get("state") or "").upper()
            if t.get("cellId") == eu or estado_t in ("", "INVALID", "BUSY"):
                continue
            # o cliente às vezes ainda lista como disponível o que não dá mais: ordem e posição só antes
            # de qualquer um dos dois travar o campeão; troca de campeão só depois de os dois travarem
            dois = (travado.get(eu, False), travado.get(t.get("cellId"), False))
            if estado_t == "AVAILABLE" and (any(dois) if tipo in ("ordem", "posicao") else not all(dois)):
                continue
            saida.append({"tipo": tipo, "id": t.get("id"), "cell": t.get("cellId"), "estado": estado_t})
    return saida


def conversa_selecao():
    for c in lcu.get("/lol-chat/v1/conversations") or []:
        if (c.get("type") or "").lower() == "championselect":
            return c.get("id")
    return None


def mensagens_chat():
    cid = conversa_selecao()
    if not cid:
        return {"ativo": False, "mensagens": []}
    msgs = lcu.get(f"/lol-chat/v1/conversations/{quote(cid, safe='')}/messages") or []
    me = lcu.get("/lol-chat/v1/me") or {}
    s = lcu.get("/lol-champ-select/v1/session") or {}
    nomes = campeoes()
    por_summoner = {}
    for m in s.get("myTeam", []):
        if m.get("summonerId"):
            por_summoner[m["summonerId"]] = (m.get("gameName") or nome_jogador(m.get("puuid"), m["summonerId"])
                                             or nomes.get(m.get("championId"), "") or "Aliado")
    saida = []
    for m in msgs[-40:]:
        sistema = (m.get("type") or "").lower() not in ("chat", "groupchat")
        if sistema and m.get("body") in ("joined_room", "left_room"):
            continue  # avisos internos do cliente, sem texto legível
        mine = bool(me) and (m.get("fromPid") == me.get("pid") or m.get("fromId") == me.get("id")
                             or bool(me.get("summonerId") and m.get("fromSummonerId") == me.get("summonerId")))
        nome = "Você" if mine else (m.get("fromGameName") or por_summoner.get(m.get("fromSummonerId")) or "Aliado")
        saida.append({"id": m.get("id"), "texto": m.get("body", ""), "eu": mine, "sistema": sistema,
                      "nome": "" if sistema else nome})
    return {"ativo": True, "conversa": cid, "mensagens": saida}


def extras_selecao():
    """Opções que mudam pouco: páginas de runas, feitiços do modo e skins do campeão."""
    if not _cache["perks"]:
        _cache["perks"] = {p["id"]: p for p in (lcu.get("/lol-game-data/assets/v1/perks.json") or [])}
    perks = _cache["perks"]
    paginas = []
    for p in lcu.get("/lol-perks/v1/pages") or []:
        if not p.get("isValid", True):
            continue
        sel = p.get("selectedPerkIds") or []
        chave = perks.get(sel[0], {}) if sel else {}
        paginas.append({"id": p["id"], "nome": p.get("name", ""), "ativa": bool(p.get("current")),
                        "icone": chave.get("iconPath") or p.get("primaryStyleIconPath") or "",
                        "icone2": p.get("secondaryStyleIconPath") or ""})
    sessao = (lcu.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}
    modo = (sessao.get("queue") or {}).get("gameMode") or "CLASSIC"
    feiticos = [{"id": f["id"], "nome": f["name"], "icone": f.get("iconPath", "")}
                for f in (lcu.get("/lol-game-data/assets/v1/summoner-spells.json") or [])
                if f.get("id", 0) > 0 and modo in (f.get("gameModes") or [])]
    skins = []
    for k in lcu.get("/lol-champ-select/v1/skin-carousel-skins") or []:
        if not k.get("unlocked") or k.get("disabled"):
            continue
        cromas = [{"id": c["id"], "nome": c.get("name", ""), "cor": (c.get("colors") or [""])[0]}
                  for c in k.get("childSkins") or [] if c.get("unlocked") and not c.get("disabled")]
        skins.append({"id": k["id"], "nome": k.get("name", ""), "imagem": k.get("tilePath") or "", "cromas": cromas})
    return {"paginas": paginas, "feiticos": feiticos, "skins": skins, "modo": modo}


GRUPOS_FILA = [("kSummonersRift", "Summoner's Rift"), ("kARAM", "ARAM"),
               ("kAlternativeLeagueGameModes", "Outros modos"), ("kJade", "Outros modos")]
FORA_DO_APP = {"TFT", "PRACTICETOOL"}  # TFT não é LoL; Modo Treino o cliente recusa criar por fora


def filas_disponiveis():
    """Filas que o cliente oferece agora, agrupadas como na tela de jogar."""
    grupos, personalizadas = {}, []
    for q in lcu.get("/lol-game-queues/v1/queues") or []:
        if q.get("queueAvailability") != "Available" or (q.get("gameMode") or "") in FORA_DO_APP:
            continue
        nome = (q.get("description") or q.get("name") or "").strip()
        if not nome:
            continue
        item = {"id": q["id"], "nome": nome, "ordem": q.get("gameSelectPriority", 0),
                "temporaria": bool(q.get("isLimitedTimeQueue"))}
        if q.get("isCustom"):
            personalizadas.append(item)
        elif q.get("isVisible"):
            if q.get("category") == "VersusAi" or q.get("gameSelectCategory") == "kVersusAI":
                grupo = "Contra IA"
            else:
                grupo = dict(GRUPOS_FILA).get(q.get("gameSelectModeGroup"), "Outros modos")
            grupos.setdefault(grupo, []).append(item)
    ordem = ["Summoner's Rift", "ARAM", "Outros modos", "Contra IA"]
    saida = [{"grupo": g, "filas": sorted(grupos[g], key=lambda x: (-x["ordem"], x["nome"]))}
             for g in ordem if g in grupos]
    return {"grupos": saida, "personalizadas": sorted(personalizadas, key=lambda x: x["id"])}


def membros_sala(lobby, eu_id):
    membros = []
    for m in lobby.get("members") or []:
        membros.append({
            "id": m.get("summonerId"),
            "nome": (m.get("gameName") or m.get("summonerName")
                     or nome_jogador(m.get("puuid"), m.get("summonerId")) or "Jogador"),
            "icone": m.get("summonerIconId") or 0,
            "lider": bool(m.get("isLeader")),
            "eu": m.get("summonerId") == eu_id,
            "bot": bool(m.get("isBot")),
            "posicoes": [m.get("firstPositionPreference") or "", m.get("secondPositionPreference") or ""],
        })
    return membros


def convites_recebidos():
    nomes = {}
    saida = []
    for c in lcu.get("/lol-lobby/v2/received-invitations") or []:
        if (c.get("state") or "") != "Pending":
            continue
        fila = (c.get("gameConfig") or {}).get("queueId")
        if fila not in nomes and fila is not None:
            nomes.update(nomes_filas())
        saida.append({"id": c.get("invitationId"), "de": c.get("fromSummonerName") or nome_jogador(summoner_id=c.get("fromSummonerId")) or "Alguém",
                      "fila": nomes.get(fila, "")})
    return saida


# quem está na fila, na seleção ou jogando não entra em sala agora (o cliente também deixa apagado)
OCUPADOS = ("inGame", "championSelect", "inQueue", "spectating")


def pode_convidar(f):
    lol = f.get("lol") or {}
    return (f.get("availability") not in ("mobile", "offline", None)
            and f.get("product") in ("league_of_legends", "teamfighttactics")
            and bool(f.get("summonerId")) and lol.get("gameStatus") not in OCUPADOS)


def social():
    """Aba Amigos: amigos com o que estão fazendo, grupos, mensagens não lidas e pedidos de amizade."""
    amigos_lcu = lcu.get("/lol-chat/v1/friends")
    if amigos_lcu is None:
        return None
    nao_lidas = {c.get("id"): c.get("unreadMessageCount") or 0
                 for c in lcu.get("/lol-chat/v1/conversations") or [] if (c.get("type") or "") == "chat"}
    filas = nomes_filas()
    amigos = []
    for f in amigos_lcu:
        lol = f.get("lol") or {}
        disp = f.get("availability") or "offline"
        grupo_sala = None
        try:
            pty = json.loads(lol.get("pty") or "null") or {}
        except ValueError:
            pty = {}
        if pty.get("partyId"):
            grupo_sala = {"id": pty["partyId"], "aberta": (lol.get("ptyType") or "") == "open",
                          "membros": len(pty.get("summoners") or []) or 1}
        no_lol = f.get("product") in ("league_of_legends", "teamfighttactics") and disp != "mobile"
        amigos.append({
            "pid": f.get("pid") or f.get("id"), "puuid": f.get("puuid") or "", "id": f.get("summonerId") or 0,
            "nome": f.get("gameName") or f.get("name") or "", "tag": f.get("gameTag") or "",
            "icone": f.get("icon") or 0, "disponivel": disp, "produto": f.get("productName") or "",
            "no_lol": no_lol, "status": lol.get("gameStatus") or "",
            "fila": filas.get(int(lol["queueId"])) if str(lol.get("queueId") or "").lstrip("-").isdigit()
            and int(lol["queueId"]) > 0 else "",
            "campeao": int(lol["championId"]) if str(lol.get("championId") or "").isdigit() else 0,
            # início da partida (relógio da Riot, em ms) para mostrar há quanto tempo está jogando
            "desde": int(lol["timeStamp"]) if lol.get("gameStatus") == "inGame" and str(lol.get("timeStamp") or "").isdigit() else 0,
            "recado": f.get("statusMessage") or "",
            "grupo": f.get("displayGroupId", f.get("groupId", 0)),
            "sala": grupo_sala,
            "nao_lidas": nao_lidas.get(f.get("pid") or f.get("id"), 0),
            "pode_convidar": pode_convidar(f),
        })
    grupos = [{"id": g.get("id"), "nome": "Geral" if (g.get("name") or "").startswith("**") else g.get("name") or "",
               "ordem": g.get("priority") or 0} for g in lcu.get("/lol-chat/v1/friend-groups") or []]
    grupos.sort(key=lambda g: -g["ordem"])
    pedidos = [{"puuid": p.get("puuid"), "nome": p.get("gameName") or p.get("name") or "", "tag": p.get("tagLine") or "",
                "icone": p.get("icon") if (p.get("icon") or -1) >= 0 else 29}
               for p in lcu.get("/lol-chat/v2/friend-requests") or [] if p.get("direction") == "in" and p.get("puuid")]
    lobby = lcu.get("/lol-lobby/v2/lobby") or {}
    return {"amigos": amigos, "grupos": grupos, "pedidos": pedidos,
            "na_sala": bool(lobby) and bool((lobby.get("localMember") or {}).get("allowedInviteOthers", True)),
            "agora": int(time.time() * 1000)}


def conversa_amigo(pid):
    """Últimas mensagens da conversa particular com um amigo (e marca como lidas)."""
    cid = quote(pid, safe="")
    msgs = lcu.get(f"/lol-chat/v1/conversations/{cid}/messages") or []
    me = lcu.get("/lol-chat/v1/me") or {}
    if (lcu.get(f"/lol-chat/v1/conversations/{cid}") or {}).get("unreadMessageCount"):
        lcu.req("PUT", f"/lol-chat/v1/conversations/{cid}", {"id": pid, "unreadMessageCount": 0})
    saida = []
    for m in msgs[-60:]:
        if (m.get("type") or "").lower() != "chat":
            continue
        eu = m.get("fromPid") == me.get("pid") or (bool(me.get("id")) and m.get("fromId") == me.get("id"))
        saida.append({"id": m.get("id"), "texto": m.get("body", ""), "eu": eu, "hora": m.get("timestamp") or ""})
    return {"mensagens": saida}


def estado():
    fase = lcu.get("/lol-gameflow/v1/gameflow-phase")
    if fase is None:
        # cliente com "Fechar o cliente durante a partida": ele some enquanto se joga, mas a partida responde
        jogo = jogo_em_andamento()
        if jogo["rodando"]:
            return {"conectado": True, "sem_cliente": True, "conta": "", "fase": "InProgress", "jogo": jogo,
                    "auto_aceitar": CONFIG["auto_aceitar"], "convites": [],
                    "resultado": (_cache.get("resultado") or {}).get("id")}
        return {"conectado": False, "auto_aceitar": CONFIG["auto_aceitar"]}
    conta = lcu.get("/lol-summoner/v1/current-summoner") or {}
    out = {
        "conectado": True,
        "conta": f'{conta.get("gameName", "")}#{conta.get("tagLine", "")}',
        "fase": fase,
        "auto_aceitar": CONFIG["auto_aceitar"],
        "convites": convites_recebidos() if fase in ("None", "Lobby") else [],
    }
    if fase in ("Lobby", "Matchmaking", "ReadyCheck"):
        lobby = lcu.get("/lol-lobby/v2/lobby") or {}
        local = lobby.get("localMember") or {}
        busca = lcu.get("/lol-matchmaking/v1/search") or {}
        rc = busca.get("readyCheck") or {}
        out["lobby"] = {
            "fila": (lobby.get("gameConfig") or {}).get("queueId"),
            "posicoes": [local.get("firstPositionPreference"), local.get("secondPositionPreference")],
            "usa_posicoes": (lobby.get("gameConfig") or {}).get("showPositionSelector", False),
            "personalizada": bool((lobby.get("gameConfig") or {}).get("isCustom")),
            "lider": local.get("isLeader", False),
            "buscando": busca.get("searchState") == "Searching",
            "tempo_fila": busca.get("timeInQueue", 0),
            "estimado": busca.get("estimatedQueueTime", 0),
            "nome": nomes_filas().get((lobby.get("gameConfig") or {}).get("queueId"), ""),
            "membros": membros_sala(lobby, conta.get("summonerId")),
            # personalizada: maxLobbySize conta também os 4 espectadores; a sala mostra as vagas dos times
            "max": (((lobby.get("gameConfig") or {}).get("maxTeamSize") or 5)
                    * ((lobby.get("gameConfig") or {}).get("numberOfTeamsInLobby") or 2)
                    if (lobby.get("gameConfig") or {}).get("isCustom")
                    else (lobby.get("gameConfig") or {}).get("maxLobbySize", 5)),
            "pode_convidar": bool(local.get("allowedInviteOthers", True)),
            "convidados": [{"nome": i.get("toSummonerName") or nome_jogador(summoner_id=i.get("toSummonerId")), "estado": i.get("state") or ""}
                           for i in lobby.get("invitations") or []
                           if i.get("state") in ("Pending", "Requested")],
        }
        out["partida"] = {
            "estado": rc.get("state"),
            "resposta": rc.get("playerResponse"),
            "timer": rc.get("timer", 0),
        }
    if fase == "ChampSelect":
        out["selecao"] = resumo_selecao()
    if fase == "InProgress":
        out["jogo"] = jogo_em_andamento()
    if fase in ("WaitingForStats", "PreEndOfGame", "EndOfGame"):
        out["honra"] = honra()
    # o celular busca o resultado completo em /api/resultado quando esse id muda
    out["resultado"] = (_cache.get("resultado") or {}).get("id")
    return out


_ctx_jogo = ssl.create_default_context()
_ctx_jogo.check_hostname = False
_ctx_jogo.verify_mode = ssl.CERT_NONE  # API do próprio jogo, só 127.0.0.1


def jogo_em_andamento():
    """API do jogo aberto (porta 2999): só responde depois da tela de carregamento.
    O evento GameStart marca o começo de verdade da partida."""
    try:
        with urllib.request.urlopen("https://127.0.0.1:2999/liveclientdata/eventdata", context=_ctx_jogo, timeout=1) as r:
            eventos = json.loads(r.read()).get("Events") or []
        with urllib.request.urlopen("https://127.0.0.1:2999/liveclientdata/gamestats", context=_ctx_jogo, timeout=1) as r:
            tempo = json.loads(r.read()).get("gameTime", 0)
    except (urllib.error.URLError, OSError, ValueError):
        return {"comecou": False, "tempo": 0, "rodando": False}
    return {"comecou": any(e.get("EventName") == "GameStart" for e in eventos), "tempo": tempo, "rodando": True}


def acao_selecao(campeao, confirmar):
    sel = resumo_selecao()
    if not sel or not sel["minha_acao"]:
        return 409, {"erro": "Não é sua vez de escolher ou banir."}
    acao = sel["minha_acao"]["id"]
    if sel["minha_acao"]["tipo"] == "intencao":
        confirmar = False  # no planejamento só se declara; travar agora pularia a vez do ban
    st, d = lcu.req("PATCH", f"/lol-champ-select/v1/session/actions/{acao}", {"championId": campeao})
    if st >= 300 or st == 0:
        return 502, {"erro": "O cliente recusou o campeão.", "detalhe": d}
    if confirmar:
        # o POST .../complete responde 204 mas é ignorado em alguns modos (visto no Modo Treino);
        # PATCH com completed=true confirma em todos. O POST fica de reserva.
        st, d = lcu.req("PATCH", f"/lol-champ-select/v1/session/actions/{acao}",
                        {"championId": campeao, "completed": True})
        if st >= 300 or st == 0:
            st, d = lcu.req("POST", f"/lol-champ-select/v1/session/actions/{acao}/complete")
        if st >= 300 or st == 0:
            return 502, {"erro": "O cliente recusou a confirmação.", "detalhe": d}
        time.sleep(0.4)
        depois = resumo_selecao()
        if depois and depois["minha_acao"] and depois["minha_acao"]["id"] == acao:
            return 502, {"erro": "O cliente não confirmou. Tente de novo."}
    return 200, {"ok": True}


def _mapa_assets():
    """Ícones de item ({id: caminho}) e campeões pelo apelido interno ({"JarvanIV": 59}), uma vez por sessão."""
    with _trava_cache:
        if _cache.get("itens") and _cache.get("alias"):
            return _cache["itens"], _cache["alias"]
    itens = {i["id"]: i.get("iconPath") or "" for i in lcu.get("/lol-game-data/assets/v1/items.json") or []}
    alias = {(c.get("alias") or "").lower(): c["id"]
             for c in lcu.get("/lol-game-data/assets/v1/champion-summary.json") or [] if c.get("id", -1) > 0}
    if itens and alias:
        with _trava_cache:
            _cache["itens"], _cache["alias"] = itens, alias
    return itens, alias


def partida_ao_vivo():
    """Placar da partida em andamento pela API do próprio jogo (porta 2999): times, K/D/A, CS, itens e ouro."""
    try:
        with urllib.request.urlopen("https://127.0.0.1:2999/liveclientdata/allgamedata", context=_ctx_jogo, timeout=2) as r:
            d = json.loads(r.read())
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not d.get("allPlayers"):
        return None
    itens, alias = _mapa_assets()
    ativo = d.get("activePlayer") or {}
    eu_id = ativo.get("riotId") or ativo.get("summonerName") or ""
    jogadores = d["allPlayers"]
    meu_time = next((j.get("team") for j in jogadores if (j.get("riotId") or j.get("summonerName")) == eu_id), "ORDER")

    def jogador(j):
        s = j.get("scores") or {}
        apelido = (j.get("rawChampionName") or "").rsplit("_", 1)[-1].lower()
        return {
            "nome": j.get("riotIdGameName") or (j.get("summonerName") or "").split("#")[0],
            "campeao": alias.get(apelido, 0), "nome_campeao": j.get("championName") or "",
            "nivel": j.get("level") or 0, "posicao": j.get("position") or "",
            "k": s.get("kills", 0), "d": s.get("deaths", 0), "a": s.get("assists", 0), "cs": s.get("creepScore", 0),
            "morto": bool(j.get("isDead")), "volta": round(j.get("respawnTimer") or 0),
            "itens": [{"id": i.get("itemID"), "icone": itens.get(i.get("itemID"), "")}
                      for i in sorted(j.get("items") or [], key=lambda i: i.get("slot", 9)) if i.get("slot", 9) < 7],
            "eu": (j.get("riotId") or j.get("summonerName")) == eu_id,
        }
    abates = {"ORDER": 0, "CHAOS": 0}
    for j in jogadores:
        abates[j.get("team", "ORDER")] = abates.get(j.get("team", "ORDER"), 0) + (j.get("scores") or {}).get("kills", 0)
    outro = "CHAOS" if meu_time == "ORDER" else "ORDER"
    return {
        "tempo": (d.get("gameData") or {}).get("gameTime", 0),
        "ouro": int(ativo.get("currentGold") or 0),
        "placar": [abates.get(meu_time, 0), abates.get(outro, 0)],
        "aliados": [jogador(j) for j in jogadores if j.get("team") == meu_time],
        "inimigos": [jogador(j) for j in jogadores if j.get("team") != meu_time],
    }


def _resumo_resultado(eog):
    """Resultado da partida a partir do bloco de estatísticas do fim de jogo."""
    def jogador(p):
        st = p.get("stats") or {}
        return {"nome": p.get("riotIdGameName") or p.get("summonerName") or "", "campeao": p.get("championId") or 0,
                "k": st.get("CHAMPIONS_KILLED", 0), "d": st.get("NUM_DEATHS", 0), "a": st.get("ASSISTS", 0),
                "cs": st.get("MINIONS_KILLED", 0) + st.get("NEUTRAL_MINIONS_KILLED", 0),
                "ouro": st.get("GOLD_EARNED", 0), "dano": st.get("TOTAL_DAMAGE_DEALT_TO_CHAMPIONS", 0),
                "nivel": st.get("LEVEL", 0), "itens": [i for i in p.get("items") or [] if i],
                "eu": bool(p.get("isLocalPlayer"))}
    times = sorted(eog.get("teams") or [], key=lambda t: not t.get("isPlayerTeam"))
    if not times:
        return None
    itens, _ = _mapa_assets()
    eu = jogador(eog.get("localPlayer") or {})
    return {
        "id": eog.get("gameId"), "vitoria": bool(times[0].get("isWinningTeam")),
        # o bloco do fim de jogo não traz a fila; a sessão do cliente ainda é a da partida nessa hora
        "duracao": eog.get("gameLength") or 0,
        "fila": (((lcu.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}).get("queue") or {}).get("description") or "",
        "eu": eu, "times": [[jogador(p) for p in t.get("players") or []] for t in times],
        "icones_itens": {i: itens.get(i, "") for t in times for p in t.get("players") or [] for i in p.get("items") or [] if i},
        "quando": int(time.time()),
    }


def honra():
    """Votação de honra do fim de partida (só existe por alguns segundos, antes do resultado)."""
    b = lcu.get("/lol-honor-v2/v1/ballot") or {}
    if not b.get("eligibleAllies") or not b.get("gameId"):
        return None
    votos = (b.get("votePool") or {}).get("votes", 0)
    honrados = {h.get("recipientPuuid") for h in b.get("honoredPlayers") or []}
    return {"partida": b["gameId"], "votos_restantes": max(0, votos - len(honrados)),
            "aliados": [{"puuid": a.get("puuid"), "id": a.get("summonerId"), "nome": a.get("summonerName") or "",
                         "campeao": a.get("championId") or 0, "posicao": a.get("role") or "",
                         "honrado": a.get("puuid") in honrados} for a in b["eligibleAllies"] if not a.get("botPlayer")]}


def vigia_fim_de_partida():
    """Guarda o resultado da última partida: o cliente apaga as estatísticas segundos depois (volta para a sala),
    então o celular mostra o que ficou guardado aqui."""
    while True:
        time.sleep(2)
        fase = lcu.get("/lol-gameflow/v1/gameflow-phase")
        if fase not in ("WaitingForStats", "PreEndOfGame", "EndOfGame"):
            continue
        eog = lcu.get("/lol-end-of-game/v1/eog-stats-block")
        if eog and eog.get("gameId") and (_cache.get("resultado") or {}).get("id") != eog["gameId"]:
            try:
                r = _resumo_resultado(eog)
            except Exception:
                r = None
            if r:
                _cache["resultado"] = r


def vigia_auto_aceitar():
    while True:
        time.sleep(1)
        if not CONFIG["auto_aceitar"]:
            continue
        rc = lcu.get("/lol-matchmaking/v1/ready-check")
        if rc and rc.get("state") == "InProgress" and rc.get("playerResponse") == "None":
            lcu.req("POST", "/lol-matchmaking/v1/ready-check/accept")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _rede_permitida(self):
        ip = ipaddress.ip_address(self.client_address[0])
        if ip.is_loopback:
            return True
        # só a rede local (Wi-Fi/cabo de casa); nada da internet nem de VPN
        return ip.is_private and ip not in ipaddress.ip_network("100.64.0.0/10")

    def _autorizado(self):
        if not self._rede_permitida():
            return False
        if not CONFIG["exigir_codigo"]:
            return True
        cookies = self.headers.get("Cookie", "")
        for parte in cookies.split(";"):
            nome, _, valor = parte.strip().partition("=")
            if nome == "lolremoto" and hmac.compare_digest(valor, CONFIG["token"]):
                return True
        return False

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            dados = json.loads(self.rfile.read(n))
        except ValueError:
            return {}
        return dados if isinstance(dados, dict) else {}

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/_painel":
            # janela do programa no próprio PC (WebView2); de fora não existe
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                return self._json(404, {"erro": "não encontrado"})
            with open(os.path.join(PASTA_WEB, "painel.html"), "rb") as f:
                corpo = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        if url.path == "/_local/mostrar":
            # outra cópia do programa foi aberta: mostra a janela desta (só aceito do próprio PC)
            if ipaddress.ip_address(self.client_address[0]).is_loopback and ao_pedir_janela:
                ao_pedir_janela()
            return self._json(200, {"ok": True})
        if url.path == "/_local/sair":
            # a desinstalação pede para esta cópia fechar. O cabeçalho próprio impede que uma página da
            # internet aberta no PC feche o programa (o navegador não manda cabeçalho próprio sem permissão)
            if (ipaddress.ip_address(self.client_address[0]).is_loopback and ao_pedir_saida
                    and self.headers.get("X-OsTrolls") == "sair"):
                self._json(200, {"ok": True})
                ao_pedir_saida()
                return
            return self._json(404, {"erro": "não encontrado"})
        if url.path in ESTATICOS and self._rede_permitida():
            arquivo, tipo = ESTATICOS[url.path]
            with open(os.path.join(PASTA_WEB, arquivo), "rb") as f:
                corpo = f.read()
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        if url.path == "/":
            token = parse_qs(url.query).get("t", [""])[0]
            # link do QR code: entrega a página já nesta resposta (sem redirecionar) e grava o cookie.
            # SameSite=Lax: aberto pela câmera, o celular trata o link como vindo de fora e não mandaria
            # um cookie Strict; a página tira o código da barra de endereço sozinha.
            pelo_qr = bool(token) and hmac.compare_digest(token, CONFIG["token"]) and self._rede_permitida()
            if not pelo_qr and not self._autorizado():
                corpo = "Leia o QR code mostrado no programa Os Trolls - LoL Remoto, no PC.".encode()
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(corpo)
                return
            with open(ARQ_PAGINA, "rb") as f:
                corpo = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            if pelo_qr:
                self.send_header("Set-Cookie", f"lolremoto={token}; Path=/; Max-Age=31536000; SameSite=Lax; HttpOnly")
            self.end_headers()
            self.wfile.write(corpo)
            return
        if not self._autorizado():
            return self._json(403, {"erro": "sem acesso"})
        validar_cache()
        if url.path == "/api/estado":
            return self._json(200, estado())
        if url.path == "/api/filas":
            return self._json(200, filas_disponiveis())
        if url.path == "/api/resultado":
            return self._json(200, {"resultado": _cache.get("resultado")})
        if url.path == "/api/partida-ao-vivo":
            return self._json(200, {"partida": partida_ao_vivo()})
        if url.path == "/api/social":
            dados = social()
            return self._json(200 if dados else 503, dados or {"erro": "Cliente do LoL fechado."})
        if url.path == "/api/conversa":
            pid = parse_qs(url.query).get("id", [""])[0]
            if not pid.endswith(".pvp.net"):
                return self._json(400, {"erro": "Amigo inválido."})
            return self._json(200, conversa_amigo(pid))
        if url.path == "/api/amigos":
            amigos = []
            for f in lcu.get("/lol-chat/v1/friends") or []:
                if f.get("availability") in (None, "offline") or not f.get("summonerId"):
                    continue
                lol = f.get("lol") or {}
                amigos.append({"id": f["summonerId"], "nome": f.get("gameName") or f.get("name") or "",
                               "tag": f.get("gameTag") or "", "icone": f.get("icon") or 0,
                               "disponivel": f.get("availability"), "produto": f.get("productName") or "",
                               "no_lol": f.get("product") == "league_of_legends",
                               # só entra em sala do LoL quem está no cliente do LoL/TFT (não no celular nem no VALORANT)
                               "pode": pode_convidar(f),
                               "status": lol.get("gameStatus") or ""})
            # no celular (app da Riot) não dá para entrar em sala; esses vão para o fim
            amigos.sort(key=lambda a: (not a["pode"], not a["no_lol"], a["disponivel"] != "chat", a["nome"].lower()))
            return self._json(200, {"amigos": amigos})
        if url.path == "/api/selecao/extras":
            return self._json(200, extras_selecao())
        if url.path == "/api/chat":
            return self._json(200, mensagens_chat())
        if url.path == "/img/asset":
            caminho = parse_qs(url.query).get("p", [""])[0]
            if not caminho.startswith("/lol-game-data/assets/") or ".." in caminho:
                return self._json(400, {"erro": "caminho inválido"})
            img = _cache["assets"].get(caminho)
            if img is None:
                st, img = lcu.req("GET", quote(caminho, safe="/._-"), bruto=True)
                if st != 200:
                    self.send_response(404)
                    self.end_headers()
                    return
                if _cache.get("bytes_assets", 0) + len(img) <= LIMITE_ASSETS:
                    _cache["assets"][caminho] = img
                    _cache["bytes_assets"] = _cache.get("bytes_assets", 0) + len(img)
            final = caminho.lower().rsplit(".", 1)[-1]
            tipo = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "svg": "image/svg+xml",
                    "webp": "image/webp"}.get(final, "image/png")
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "max-age=604800")
            self.send_header("Content-Length", str(len(img)))
            self.end_headers()
            self.wfile.write(img)
            return
        if url.path == "/api/campeoes":
            mapa = campeoes()
            escolhiveis = lcu.get("/lol-champ-select/v1/pickable-champion-ids")
            baniveis = lcu.get("/lol-champ-select/v1/bannable-champion-ids")
            # fora da fase de bans o cliente responde [-1]: aí a lista ainda não vale (a página pede de novo no ban)
            baniveis = [i for i in baniveis or [] if i > 0] or None
            favs = {"pick": [], "ban": []}
            favs.update(CONFIG.get("favoritos") or {})
            # lanes de cada campeão: a mesma lista que o cliente usa no filtro por posição
            with _trava_cache:
                lanes = _cache.get("lanes")
            if not lanes:
                bruto = lcu.get("/lol-perks/v1/recommended-champion-positions") or {}
                lanes = {int(k): v.get("recommendedPositions") or [] for k, v in bruto.items() if str(k).isdigit()}
                if lanes:
                    with _trava_cache:
                        _cache["lanes"] = lanes
            return self._json(200, {
                "lanes": lanes,
                "todos": [{"id": i, "nome": n} for i, n in sorted(mapa.items(), key=lambda x: x[1])],
                "escolhiveis": escolhiveis,
                "baniveis": baniveis,
                "favoritos": favs,
                "ultimos": CONFIG.get("ultimos") or {},
                "favoritos_rota": favoritos_rota(),
            })
        if url.path.startswith("/img/campeao/"):
            try:
                cid = int(url.path.rsplit("/", 1)[1])
            except ValueError:
                return self._json(400, {"erro": "id inválido"})
            img = _cache["icones"].get(cid)
            if img is None:
                st, img = lcu.req("GET", f"/lol-game-data/assets/v1/champion-icons/{cid}.png", bruto=True)
                if st != 200:
                    self.send_response(404)
                    self.end_headers()
                    return
                _cache["icones"][cid] = img
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "max-age=604800")
            self.send_header("Content-Length", str(len(img)))
            self.end_headers()
            self.wfile.write(img)
            return
        self._json(404, {"erro": "não encontrado"})

    def do_POST(self):
        if not self._autorizado():
            return self._json(403, {"erro": "sem acesso"})
        rota = urlparse(self.path).path
        validar_cache()
        c = self._corpo()

        def repassa(metodo, caminho, corpo=None):
            st, d = lcu.req(metodo, caminho, corpo)
            if st == 0:
                return self._json(503, {"erro": "Cliente do LoL fechado."})
            if st >= 300:
                msg = (d or {}).get("message") if isinstance(d, dict) else None
                return self._json(502, {"erro": traduz_erro(msg) or f"O cliente respondeu {st}."})
            return self._json(200, {"ok": True})

        if rota == "/api/fila/criar":
            try:
                fila = int(c.get("fila", 0))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Fila inválida."})
            disponiveis = filas_disponiveis()
            if any(f["id"] == fila for f in disponiveis["personalizadas"]):
                # personalizada: o cliente decide mapa e tipo de escolha só pelo queueId
                return repassa("POST", "/lol-lobby/v2/lobby", dict(SALA_PERSONALIZADA, queueId=fila))
            if not any(f["id"] == fila for g in disponiveis["grupos"] for f in g["filas"]):
                return self._json(400, {"erro": "Essa fila não está disponível agora."})
            return repassa("POST", "/lol-lobby/v2/lobby", {"queueId": fila})
        if rota == "/api/convidar":
            try:
                alvo = int(c.get("id"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Amigo inválido."})
            return repassa("POST", "/lol-lobby/v2/lobby/invitations", [{"toSummonerId": alvo}])
        if rota == "/api/honrar":
            h = honra()
            alvo = next((a for a in (h or {}).get("aliados", []) if a["puuid"] == c.get("puuid")), None)
            if not h or not alvo:
                return self._json(409, {"erro": "A votação de honra já terminou."})
            if not h["votos_restantes"]:
                return self._json(409, {"erro": "Você já usou seus votos de honra."})
            return repassa("POST", "/lol-honor-v2/v1/honor-player",
                           {"gameId": h["partida"], "honorType": "HEART", "puuid": alvo["puuid"], "summonerId": alvo["id"] or 0})
        if rota == "/api/jogar-de-novo":
            return repassa("POST", "/lol-lobby/v2/play-again")
        if rota == "/api/amigo/entrar":
            sala = str(c.get("sala") or "")
            if not sala:
                return self._json(400, {"erro": "Grupo inválido."})
            return repassa("POST", f"/lol-lobby/v2/party/{quote(sala, safe='')}/join")
        if rota == "/api/amigo/pedido":
            puuid, acao = str(c.get("puuid") or ""), c.get("acao")
            if not puuid or acao not in ("aceitar", "recusar"):
                return self._json(400, {"erro": "Pedido inválido."})
            caminho = f"/lol-chat/v2/friend-requests/{quote(puuid, safe='')}"
            if acao == "recusar":
                return repassa("DELETE", caminho)
            return repassa("PUT", caminho, {"direction": "both"})
        if rota == "/api/conversa":
            pid, texto = str(c.get("id") or ""), str(c.get("texto", "")).strip()[:500]
            if not pid.endswith(".pvp.net") or not texto:
                return self._json(400, {"erro": "Mensagem inválida."})
            cid = quote(pid, safe="")
            corpo = {"body": texto, "type": "chat"}
            if lcu.get(f"/lol-chat/v1/conversations/{cid}") is None:
                # ainda não existe conversa aberta com esse amigo: abre antes de mandar
                lcu.req("POST", "/lol-chat/v1/conversations", {"id": pid, "type": "chat"})
            return repassa("POST", f"/lol-chat/v1/conversations/{cid}/messages", corpo)
        if rota == "/api/membro":
            acao = c.get("acao")
            try:
                alvo = int(c.get("id"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Jogador inválido."})
            if acao not in ("kick", "promote"):
                return self._json(400, {"erro": "Ação inválida."})
            return repassa("POST", f"/lol-lobby/v2/lobby/members/{alvo}/{acao}")
        if rota == "/api/convite":
            acao, cid = c.get("acao"), str(c.get("id") or "")
            if acao not in ("accept", "decline") or not cid:
                return self._json(400, {"erro": "Convite inválido."})
            return repassa("POST", f"/lol-lobby/v2/received-invitations/{quote(cid, safe='')}/{acao}")
        if rota == "/api/fila/iniciar-personalizada":
            return repassa("POST", "/lol-lobby/v1/lobby/custom/start-champ-select")
        if rota == "/api/fila/sair":
            return repassa("DELETE", "/lol-lobby/v2/lobby")
        if rota == "/api/fila/buscar":
            return repassa("POST", "/lol-lobby/v2/lobby/matchmaking/search")
        if rota == "/api/fila/parar":
            return repassa("DELETE", "/lol-lobby/v2/lobby/matchmaking/search")
        if rota == "/api/fila/posicoes":
            p1, p2 = c.get("primeira"), c.get("segunda")
            if p1 not in POSICOES or p2 not in POSICOES:
                return self._json(400, {"erro": "Posição inválida."})
            return repassa("PUT", "/lol-lobby/v2/lobby/members/localMember/position-preferences",
                           {"firstPreference": p1, "secondPreference": p2})
        if rota == "/api/partida/aceitar":
            return repassa("POST", "/lol-matchmaking/v1/ready-check/accept")
        if rota == "/api/partida/recusar":
            return repassa("POST", "/lol-matchmaking/v1/ready-check/decline")
        if rota == "/api/favorito":
            # liga/desliga um campeão nos favoritos de escolha ("pick") ou de ban ("ban"); fica no config do PC
            tipo = c.get("tipo")
            try:
                campeao = int(c.get("campeao"))
            except (TypeError, ValueError):
                campeao = 0
            if tipo not in ("pick", "ban") or campeao <= 0:
                return self._json(400, {"erro": "Favorito inválido."})
            favs = {"pick": [], "ban": []}
            favs.update(CONFIG.get("favoritos") or {})
            lista = [x for x in favs.get(tipo) or [] if x != campeao]
            if len(lista) == len(favs.get(tipo) or []):
                lista.append(campeao)
            favs[tipo] = lista
            CONFIG["favoritos"] = favs
            salvar_config(CONFIG)
            return self._json(200, {"favoritos": favs})
        if rota == "/api/auto-aceitar":
            CONFIG["auto_aceitar"] = bool(c.get("ligado"))
            salvar_config(CONFIG)
            return self._json(200, {"ok": True, "auto_aceitar": CONFIG["auto_aceitar"]})
        if rota == "/api/runas":
            try:
                pagina = int(c.get("pagina"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Página inválida."})
            return repassa("PUT", "/lol-perks/v1/currentpage", pagina)
        if rota == "/api/feiticos":
            try:
                f1, f2 = int(c.get("f1")), int(c.get("f2"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Feitiço inválido."})
            return repassa("PATCH", "/lol-champ-select/v1/session/my-selection", {"spell1Id": f1, "spell2Id": f2})
        if rota == "/api/skin":
            try:
                skin = int(c.get("skin"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Skin inválida."})
            return repassa("PATCH", "/lol-champ-select/v1/session/my-selection", {"selectedSkinId": skin})
        if rota == "/api/troca":
            tipo, acao = c.get("tipo"), c.get("acao")
            if tipo not in TIPOS_TROCA or acao not in ("request", "accept", "decline", "cancel"):
                return self._json(400, {"erro": "Troca inválida."})
            try:
                tid = int(c.get("id"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Troca inválida."})
            return repassa("POST", f"/lol-champ-select/v1/session/{TIPOS_TROCA[tipo]}/{tid}/{acao}")
        if rota == "/api/aram/rolar":
            return repassa("POST", "/lol-champ-select/v1/session/my-selection/reroll")
        if rota == "/api/aram/banco":
            try:
                campeao = int(c.get("campeao"))
            except (TypeError, ValueError):
                return self._json(400, {"erro": "Campeão inválido."})
            return repassa("POST", f"/lol-champ-select/v1/session/bench/swap/{campeao}")
        if rota == "/api/chat":
            texto = str(c.get("texto", "")).strip()[:500]
            cid = conversa_selecao()
            if not texto or not cid:
                return self._json(400, {"erro": "Sem chat da seleção agora."})
            return repassa("POST", f"/lol-chat/v1/conversations/{quote(cid, safe='')}/messages",
                           {"body": texto, "type": "chat"})
        if rota in ("/api/selecao/marcar", "/api/selecao/confirmar"):
            try:
                campeao = int(c.get("campeao", 0))
            except (TypeError, ValueError):
                campeao = 0
            if campeao <= 0:
                return self._json(400, {"erro": "Campeão inválido."})
            st, d = acao_selecao(campeao, rota.endswith("confirmar"))
            return self._json(st, d)
        self._json(404, {"erro": "não encontrado"})

