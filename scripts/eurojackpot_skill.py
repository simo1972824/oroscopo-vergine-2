#!/usr/bin/env python3
"""Eurojackpot "skill": calcolo automatico della schedina per la prossima estrazione.

Uso:
    python3 scripts/eurojackpot_skill.py                 # schedina per la prossima estrazione (mar/ven 19:30)
    python3 scripts/eurojackpot_skill.py --fetch         # aggiorna i ritardatari da eurojackpot24.com (se online)
    python3 scripts/eurojackpot_skill.py --verify 3 8 13 46 41 --euro 6 11 --draw 2 15 17 27 33 --deuro 2 9
    python3 scripts/eurojackpot_skill.py --write SCHEDINA.md   # scrive il report su file

Metodo (tutti i calcoli combinati):
  - ritardatari attuali (peso 35%) e record storici dal 2012 (peso 25%)
  - presenze nelle previsioni/sistemi online (peso 20%)
  - anti-affollamento numeri > 31 (peso 20%)
  - vincoli: 3 dispari + 2 pari, almeno 2 numeri > 31, radice numerologica della data coperta
  - euronumeri: i due piu' ritardati (6 e poi 4/11/12)
  - copertura numerologica sulle estrazioni future fino al 30/06/2027

NOTA: ogni estrazione e' indipendente. Il 5+2 resta 1 su 139.838.160.
Gioca solo 2 euro.
"""
import argparse
import re
import sys
import urllib.request
from datetime import date, timedelta
from itertools import combinations

TZ_ITALY_OFFSET = 1  # CET inverno; il calcolo usa le date, non l'ora locale

# --- Dati attuali (post estrazione n.101 del 15/12/2026) ---
DELAY = {8: 41, 3: 37, 13: 37, 9: 30, 31: 29, 14: 27, 10: 23, 48: 22, 6: 21, 50: 20,
         41: 19, 46: 19, 45: 17, 11: 14, 38: 14, 30: 11, 12: 9, 44: 9, 5: 8, 7: 8,
         43: 11, 1: 1, 4: 2, 2: 0, 15: 0, 17: 0, 27: 0, 33: 0}
EURO_DELAY = {6: 11, 4: 9, 12: 9, 11: 8, 3: 5, 10: 4, 5: 3, 7: 2, 8: 2, 1: 1, 2: 0, 9: 0}
MAX_STORICO = {5: 70, 12: 69, 50: 63, 44: 60, 10: 57, 46: 50, 2: 49, 6: 48, 13: 46,
               3: 45, 9: 45, 31: 45, 14: 45, 45: 44, 30: 44, 41: 43, 11: 42, 8: 41, 7: 41, 1: 41, 48: 39}
OTHERS = {3, 16, 19, 37, 44, 2, 17, 25, 41}  # numeri spia / sistemi consigliati online (Xamig, GiGiLoTTo)
LAST_DRAW = {"date": date(2026, 12, 15), "nums": {2, 15, 17, 27, 33}, "euro": {2, 9}}
HORIZON_END = date(2027, 6, 30)


def root(n: int) -> int:
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


def next_draws(start: date, end: date):
    d, out = start, []
    while d <= end:
        if d.weekday() in (1, 4):  # martedi' / venerdi'
            out.append(d)
        d += timedelta(days=1)
    return out


def next_draw(today: date) -> date:
    d = today
    while True:
        if d.weekday() in (1, 4) and (d > today or d == today):
            return d
        d += timedelta(days=1)


def fetch_delays():
    """Scarica i ritardatari attuali da eurojackpot24.com (best effort)."""
    try:
        html = urllib.request.urlopen(
            "https://eurojackpot24.com/it/numeri-ritardatari", timeout=20
        ).read().decode("utf-8", "ignore")
        nums, euros = {}, {}
        m = re.search(r"## I venti numeri pi\u00f9 attesi(.*?)## Euronumeri", html, re.S)
        if m:
            for n, d in re.findall(r"\|\s*\d+\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", m.group(1)):
                nums[int(n)] = int(d)
        m = re.search(r"## Euronumeri(.*?)## ", html, re.S)
        if m:
            for n, d in re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|", m.group(1)):
                euros[int(n)] = int(d)
        if nums:
            return nums, euros
    except Exception as e:
        print(f"[fetch] non riuscito ({e}); uso i dati incorporati", file=sys.stderr)
    return dict(DELAY), dict(EURO_DELAY)


def score(n: int, delay: dict) -> float:
    s = 0.35 * (delay.get(n, 0) / 41.0)
    s += 0.25 * (MAX_STORICO.get(n, 0) / 70.0)
    if n in OTHERS:
        s += 0.20
    if n > 31:
        s += 0.20
    return s


def build(draw_date: date, delay: dict, euro_delay: dict):
    draws = next_draws(draw_date, HORIZON_END)
    dr = {d: root(int(f"{d.day:02d}{d.month:02d}{d.year}")) for d in draws}
    cand = sorted(range(1, 51), key=lambda n: -score(n, delay))[:18]
    best = []
    for combo in combinations(cand, 5):
        if sum(n % 2 for n in combo) != 3:      # 3 dispari + 2 pari
            continue
        if sum(1 for n in combo if n > 31) < 2:  # anti-affollamento
            continue
        for e1, e2 in combinations([6, 4, 12, 11], 2):
            if 6 not in (e1, e2):
                continue
            roots = {root(n) for n in combo} | {root(e1), root(e2)}
            if dr[draw_date] not in roots:        # radice della data coperta
                continue
            cov = sum(1 for x in draws if dr[x] in roots)
            tot = sum(score(n, delay) for n in combo) + 0.5 * (euro_delay[e1] + euro_delay[e2]) / 11.0
            best.append((cov, tot, sorted(combo), sorted((e1, e2)), sorted(roots)))
    best.sort(key=lambda t: (-t[0], -t[1]))
    return best[0], len(draws), dr


def verify(nums, euros, draw_nums, draw_euros):
    hn, he = len(set(nums) & set(draw_nums)), len(set(euros) & set(draw_euros))
    win = {(5, 2), (5, 1), (5, 0), (4, 2), (4, 1), (4, 0), (3, 2), (3, 1),
           (2, 2), (3, 0), (2, 1), (1, 2)}
    return hn, he, (hn, he) in win


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="aggiorna ritardatari da eurojackpot24.com")
    ap.add_argument("--write", metavar="FILE", help="scrivi il report su file")
    ap.add_argument("--verify", nargs=5, type=int, metavar=("N1", "N2", "N3", "N4", "N5"))
    ap.add_argument("--euro", nargs=2, type=int)
    ap.add_argument("--draw", nargs=5, type=int)
    ap.add_argument("--deuro", nargs=2, type=int)
    args = ap.parse_args()

    delay, euro_delay = (fetch_delays() if args.fetch else (dict(DELAY), dict(EURO_DELAY)))

    if args.verify:
        hn, he, won = verify(args.verify, args.euro or [0, 0], args.draw or [], args.deuro or [])
        print(f"Verifica schedina {sorted(args.verify)} / {args.euro}: "
              f"{hn}+{he} -> {'VINCITA' if won else 'nessun premio'}")
        return

    today = date.today()
    nd = next_draw(today + timedelta(days=1) if today.weekday() in (1, 4) else today)
    (cov, tot, nums, eur, roots), ndraws, dr = build(nd, delay, euro_delay)
    # numero del concorso: n.99 = 08/12/2026, poi un concorso ogni mar/ven
    n_concorso = 98 + len(next_draws(date(2026, 12, 8), nd))

    lines = [
        f"# Eurojackpot skill - report del {today.isoformat()}",
        "",
        f"- Prossima estrazione: **{nd.strftime('%a %d/%m/%Y')}** (ore 19:30, chiusura 19:00), n. {n_concorso}",
        f"- **Schedina consigliata (2 euro): numeri {nums}, euronumeri {eur}**",
        f"- Parita': 3 dispari + 2 pari; numeri >31: {[n for n in nums if n > 31]}; "
        f"somma {sum(nums)} + {sum(eur)} = {sum(nums) + sum(eur)}",
        f"- Radice {nd.strftime('%d/%m/%Y')} = {dr[nd]} (coperta); radici coperte: {roots}",
        f"- Copertura numerologica futura: {cov}/{ndraws} estrazioni fino al {HORIZON_END.isoformat()}",
        f"- Ultima estrazione: {LAST_DRAW['date'].isoformat()} numeri {sorted(LAST_DRAW['nums'])} "
        f"euronumeri {sorted(LAST_DRAW['euro'])}",
        "",
        "> Promemoria: ogni estrazione e' indipendente; 5+2 = 1 su 139.838.160. Gioca solo 2 euro.",
        "",
    ]
    out = "\n".join(lines)
    print(out)
    if args.write:
        with open(args.write, "w") as f:
            f.write(out)
        print(f"[write] report salvato in {args.write}")


if __name__ == "__main__":
    main()
