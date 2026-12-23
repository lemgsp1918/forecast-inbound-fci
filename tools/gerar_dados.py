#!/usr/bin/env python3
"""Gera o dados.json do Forecast do Inbound FCI-IVA a partir de leituras do Azure DevOps.

Uso: python tools/gerar_dados.py entrada.json [--dados dados.json] [--saida dados.json]

Calendário, capacidade e férias vêm da Capacity do time no Azure DevOps. O calendário de reserva, em tools/forecast.json,
só cobre o que ainda não está cadastrado lá. O cálculo do forecast é feito pela página. Nada é gravado se alguma
validação falhar.

entrada.json (caminhos relativos à pasta do próprio entrada.json):
{
  "agora": "2026-12-22T20:10:00-03:00",
  "ids": [ids da consulta de Demandas],
  "itens": ["lote1.txt", ...],             saída bruta de wit_work_item get_batch
  "iteracoes": "iteracoes.txt",            saída bruta de work list_team_iterations ([] = nenhuma sprint cadastrada)
  "capacidades": {"<id da sprint>": "cap1.txt"},  saídas brutas de work get_team_capacity; sprint sem capacity fica de fora
  "ocultar": ["Nome de cliente"]           termos trocados por [cliente] nos textos (opcional)
}
"""
import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
PASTA = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(PASTA, "forecast.json"), encoding="utf-8"))
FERIADOS = {date.fromisoformat(d) for d in CFG["feriados"]}
# coluna usada pela página -> campo no Azure DevOps
CAMPOS = {
    "ID": "System.Id",
    "Work Item Type": "System.WorkItemType",
    "Title": "System.Title",
    "State": "System.State",
    "Area Path": "System.AreaPath",
    "Iteration Path": "System.IterationPath",
    "Parent": "System.Parent",
    "Ordem de Planejamento": "Custom.OrdemdePlanejamento",
    "Macro ABAP": "Custom.EstimativaMacro",
    "Start Date": "Microsoft.VSTS.Scheduling.StartDate",
    "Cliente": "Custom.Cliente",
    "Decisão Produto": "Custom.d9cae60e-f507-4ff7-bb70-429dcf2e6b5d",
    "Impedimento": "Custom.Impedimento",
    "Motivo do Impedimento": "Custom.MotivodoImpediento",
    "Closed Date": "Microsoft.VSTS.Common.ClosedDate",
}
COLUNAS = list(CAMPOS) + ["Assigned To", "Activity"]  # as duas últimas a página exige, mas não usa: vão vazias
DATAS = {"Start Date", "Closed Date"}
ORIGENS = ("Azure DevOps", "Datas do Azure DevOps, capacidade de reserva", "Calendário de reserva")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
GENERICAS = {"brasil", "comercio", "servico", "servicos", "sistemas", "industria", "distribuidora", "ltda", "linhas"}


class Erro(Exception):
    pass


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def ler_json(caminho, abre):
    """Lê a saída bruta de uma ferramenta MCP, ignorando as linhas de aviso antes e depois do JSON."""
    texto = open(caminho, encoding="utf-8").read()
    if re.match(r'\s*\[\s*\{\s*"type":\s*"text"', texto):  # na nuvem a saída vem embrulhada em blocos de texto
        texto = "\n".join(p.get("text", "") for p in json.loads(texto))
    m = re.search("^" + re.escape(abre), texto, re.M)
    if not m:
        raise Erro(f"{caminho}: formato inesperado")
    return json.JSONDecoder().raw_decode(texto[m.start():])[0]


def data_br(iso):
    """Data no fuso de São Paulo, como aparece na tela do Azure DevOps."""
    if not iso:
        return ""
    return datetime.fromisoformat(re.sub(r"\.\d+", "", iso).replace("Z", "+00:00")).astimezone(BRT).strftime("%d/%m/%Y")


def dia(iso):
    return date.fromisoformat(iso[:10])


def semana(ini, fim):
    """Dias de segunda a sexta, inclusive feriados."""
    return [d for d in (ini + timedelta(days=n) for n in range((fim - ini).days + 1)) if d.weekday() < 5]


def ocultador(termos):
    termos = sorted({t for t in termos if t}, key=len, reverse=True)
    if not termos:
        return lambda s: s
    # "_" conta como separador: há títulos como CLIENTE_4tax-Inbound
    padrao = re.compile(r"(?<![^\W_])(?:" + "|".join(re.escape(t) for t in termos) + r")(?![^\W_])", re.I)
    return lambda s: re.sub(r"\[\[cliente\]\]", "[cliente]", padrao.sub("[cliente]", s))


def demandas(itens, ocultar):
    internas = {norm(c) for c in CFG["clientes_internos"]}
    linhas = []
    for i in sorted(itens):
        f, linha = itens[i], {}
        cliente = str(f.get(CAMPOS["Cliente"]) or "").strip()
        do_cliente = bool(cliente) and norm(cliente) not in internas
        # além da lista, esconde no título as palavras do nome do cliente da própria demanda
        proprias = [p for p in re.findall(r"\w{3,}", cliente) if norm(p) not in GENERICAS] if do_cliente else []
        limpar = ocultador(list(ocultar) + proprias)
        for col, campo in CAMPOS.items():
            v = f.get(campo)
            if v is None:
                v = ""
            elif isinstance(v, bool):
                v = int(v)
            elif isinstance(v, float) and v == int(v):
                v = int(v)
            v = str(v).strip()
            if col in DATAS:
                v = data_br(v)
            elif col == "Cliente":
                v = "[cliente]" if do_cliente else v
            elif col in ("Title", "Motivo do Impedimento"):
                v = EMAIL.sub("[e-mail]", limpar(re.sub(r"\s+", " ", v)))
            linha[col] = v
        linha.update({"Assigned To": "", "Activity": ""})
        linhas.append(linha)
    return linhas


def ler_capacity(bruto, ignoradas):
    """Horas por dia de cada pessoa que conta como ABAP. Atividade em branco conta."""
    contam = {norm(a) for a in CFG["atividades_abap"]} | {""}
    pessoas = []
    for p in bruto["teamMembers"]:
        horas = 0
        for a in p.get("activities") or []:
            if norm(a.get("name")) in contam:
                horas += a.get("capacityPerDay") or 0
            elif a.get("capacityPerDay"):
                ignoradas.add(a["name"])
        if horas:
            pessoas.append((horas, p.get("daysOff") or []))
    return pessoas


def linha_sprint(nome, ini, fim, total, roadmap, origem):
    return {"Sprint": nome, "Data início": ini.strftime("%d/%m/%Y"), "Data fim": fim.strftime("%d/%m/%Y"),
            "Roadmap": roadmap, "ABAP (h)": f"{round(total, 4):g}", "Origem": origem}


def reserva():
    r = CFG["calendario_reserva"]
    for nome, ini, fim, total, roadmap in r["sprints"]:
        yield nome, date.fromisoformat(ini), date.fromisoformat(fim), total, roadmap


def calendario(iteracoes, capacidades):
    """Sprints do Azure DevOps e, só no período que elas não cobrem, as do calendário de reserva."""
    ignoradas, sem_capacity, linhas, folgas, ado = set(), [], [], {}, []
    base = list(reserva())
    por_dia_reserva = CFG["calendario_reserva"]["horas_por_dia"]
    for s in iteracoes:
        at = s.get("attributes") or {}
        if at.get("startDate") and at.get("finishDate"):
            ado.append((dia(at["startDate"]), dia(at["finishDate"]), s["name"].strip(), s["id"]))
    ado.sort()

    def faixa(d):  # Agora / Próximo / Futuro, pelo calendário de reserva
        return next((r for _, _, fim, _, r in base if d <= fim), base[-1][4])

    for ini, fim, nome, sid in ado:
        uteis = [d for d in semana(ini, fim) if d not in FERIADOS]
        pessoas = ler_capacity(capacidades[sid], ignoradas) if sid in capacidades else []
        origem = ORIGENS[0]
        por_dia = sum(h for h, _ in pessoas)
        if not pessoas:
            por_dia, origem = por_dia_reserva, ORIGENS[1]
            if fim >= CFG_HOJE:
                sem_capacity.append(nome)
        # a página divide o total pelos dias de semana e tira os feriados: o total vai com eles
        linhas.append((ini, linha_sprint(nome, ini, fim, por_dia * len(semana(ini, fim)), faixa(ini), origem)))
        for horas, periodos in pessoas:
            fora = {d for o in periodos for d in semana(dia(o["start"]), dia(o["end"]))}
            for d in fora & set(uteis):
                folgas[d] = folgas.get(d, 0) + horas
    for nome, ini, fim, total, roadmap in base:
        dias = [d for d in semana(ini, fim) if not any(a <= d <= b for a, b, *_ in ado)]
        if not dias:
            continue
        if ado and dias != semana(dias[0], dias[-1]):
            raise Erro(f"a sprint de reserva {nome} ficou partida por uma sprint do Azure DevOps; ajuste tools/forecast.json")
        if dias != semana(ini, fim):  # coberta em parte: fica só o restante, na mesma proporção de horas
            total, ini, fim = total * len(dias) / len(semana(ini, fim)), dias[0], dias[-1]
        # as horas da reserva já descontam feriados: compensa a parte que a página vai tirar
        uteis = [d for d in dias if d not in FERIADOS]
        total = total * len(dias) / len(uteis) if uteis else 0
        nomes = {x["Sprint"] for _, x in linhas}
        linhas.append((ini, linha_sprint(nome if nome not in nomes else nome + " (reserva)", ini, fim, total, roadmap, ORIGENS[2])))
    linhas.sort(key=lambda x: x[0])
    return [x for _, x in linhas], folgas, sem_capacity, sorted(ignoradas)


def ausencias(folgas):
    """Horas ausentes por dia, em períodos, sem identificar pessoas."""
    linhas = []
    for d in sorted(folgas):
        ult = linhas[-1] if linhas else None
        if ult and ult["Horas"] == folgas[d] and not [x for x in semana(date.fromisoformat(ult["Fim"]), d)[1:-1] if x not in FERIADOS]:
            ult["Fim"] = d.isoformat()
        else:
            linhas.append({"Início": d.isoformat(), "Fim": d.isoformat(), "Horas": folgas[d]})
    return linhas


def data_pt(s):
    return datetime.strptime(s, "%d/%m/%Y").date()


def validar(novo, antes=None):
    """Usada aqui e pela tarefa que publica no GitHub."""
    texto = json.dumps(novo, ensure_ascii=False)
    if EMAIL.search(texto):
        raise Erro("há e-mail em dados.json")
    quando = datetime.fromisoformat(novo["atualizado_em"])
    ds, cal = novo["demandas"], novo["calendario"]
    if not ds or any(set(d) != set(COLUNAS) for d in ds):
        raise Erro("demandas vazias ou com colunas diferentes do esperado")
    if len({d["ID"] for d in ds}) != len(ds):
        raise Erro("demanda repetida")
    internas = {norm(c) for c in CFG["clientes_internos"]} | {"", "[cliente]"}
    if any(norm(d["Cliente"]) not in internas for d in ds):
        raise Erro("há nome de cliente na coluna Cliente")
    fim_anterior, nomes = None, set()
    for s in cal:
        ini, fim = data_pt(s["Data início"]), data_pt(s["Data fim"])
        if fim < ini or s["Sprint"] in nomes or (fim_anterior and ini <= fim_anterior):
            raise Erro(f"calendário: sprint repetida, inválida ou sobreposta: {s['Sprint']}")
        if s["Origem"] not in ORIGENS or not 0 <= float(s["ABAP (h)"]) < 2000 or not semana(ini, fim):
            raise Erro(f"calendário: capacidade ou origem inesperada em {s['Sprint']}")
        fim_anterior = fim
        nomes.add(s["Sprint"])
    if not cal or fim_anterior < quando.date():
        raise Erro("o calendário não cobre a data de hoje")
    for a in novo["ausencias"]:
        if set(a) != {"Início", "Fim", "Horas"} or not a["Horas"] > 0:
            raise Erro("ausência em formato inesperado")
    if antes and len(ds) < 0.9 * len(antes["demandas"]):
        raise Erro(f"só {len(ds)} demandas; antes eram {len(antes['demandas'])}")


def main():
    global CFG_HOJE
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("--dados", default=os.path.join(PASTA, "..", "dados.json"))
    ap.add_argument("--saida")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    ent = json.load(open(a.entrada, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.entrada))
    antes = json.load(open(a.dados, encoding="utf-8")) if os.path.exists(a.dados) else None
    agora = datetime.fromisoformat(ent["agora"]).astimezone(BRT)
    CFG_HOJE = agora.date()

    itens = {}
    for n in ent["itens"]:
        itens.update({w["id"]: w["fields"] for w in ler_json(os.path.join(base, n), "[")})
    if set(itens) != set(ent["ids"]):
        raise Erro(f"IDs que faltam ou sobram nos lotes: {sorted(set(itens) ^ set(ent['ids']))[:20]}")
    if any(f.get("System.WorkItemType") != "Demanda" or f.get("System.AreaPath") != CFG["area"] for f in itens.values()):
        raise Erro("há item que não é Demanda da área esperada")

    iteracoes = ler_json(os.path.join(base, ent["iteracoes"]), "[")
    capacidades = {k: ler_json(os.path.join(base, n), "{") for k, n in ent["capacidades"].items()}
    if set(capacidades) - {s["id"] for s in iteracoes}:
        raise Erro("há capacity de sprint que não está em iteracoes")
    cal, folgas, sem_capacity, ignoradas = calendario(iteracoes, capacidades)
    novo = {
        "atualizado_em": agora.isoformat(timespec="seconds"),
        "demandas": demandas(itens, ent.get("ocultar", [])),
        "calendario": cal,
        "ausencias": ausencias(folgas),
        "feriados": CFG["feriados"],
    }
    validar(novo, antes)
    saida = a.saida or a.dados
    with open(saida + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(novo, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(saida + ".tmp", saida)

    velhos = {d["ID"]: d for d in antes["demandas"]} if antes else {}
    ids = {d["ID"] for d in novo["demandas"]}
    futuras = [s for s in cal if data_pt(s["Data fim"]) >= CFG_HOJE]
    print(json.dumps({
        "atualizado_em": novo["atualizado_em"], "demandas": len(ids),
        "novas": sorted(ids - set(velhos), key=int) if antes else "primeira execução",
        "sairam": sorted(set(velhos) - ids, key=int),
        "mudaram_de_estado": {d["ID"]: [velhos[d["ID"]]["State"], d["State"]] for d in novo["demandas"]
                              if d["ID"] in velhos and velhos[d["ID"]]["State"] != d["State"]},
        "sprints_por_origem": {o: [s["Sprint"] for s in futuras if s["Origem"] == o] for o in ORIGENS},
        "sprints_sem_capacity": sem_capacity, "atividades_ignoradas": ignoradas,
        "ultima_sprint": cal[-1]["Sprint"], "ausencias": novo["ausencias"]}, ensure_ascii=False, indent=1))


CFG_HOJE = datetime.now(BRT).date()

if __name__ == "__main__":
    try:
        main()
    except Erro as e:
        sys.exit(f"ERRO: {e}")
