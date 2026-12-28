"""Prova robot/statistiche.py senza rete: risposte finte nel formato di API-Football v3."""
import datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import statistiche as S


def fx(fid, g, h, a, date, st, gh=None, ga=None):
    return {'fixture': {'id': fid, 'date': date, 'status': {'short': st}}, 'league': {'round': 'Regular Season - %d' % g},
            'teams': {'home': {'id': h[0], 'name': h[1]}, 'away': {'id': a[0], 'name': a[1]}}, 'goals': {'home': gh, 'away': ga}}


INT, MIL, ROM, LAZ = (505, 'Inter'), (489, 'AC Milan'), (497, 'AS Roma'), (487, 'Lazio')


def pl(pid, name, pos, team, app, lin, mins, gol, ass, yel=0, red=0, conc=0, rat='7.0', ps=0, pm=0):
    return {'player': {'id': pid, 'name': name, 'age': 25}, 'statistics': [{'league': {'id': 135}, 'team': {'id': team[0], 'name': team[1]},
            'games': {'appearences': app, 'lineups': lin, 'minutes': mins, 'position': pos, 'rating': rat},
            'goals': {'total': gol, 'assists': ass, 'conceded': conc}, 'cards': {'yellow': yel, 'red': red},
            'penalty': {'scored': ps, 'missed': pm, 'saved': 0}, 'shots': {'total': 10}}]}


def fpl(pid, mins, sub, gol=0, ass=0, pos='F', rat='7.2', conc=None):
    return {'player': {'id': pid}, 'statistics': [{'games': {'minutes': mins, 'substitute': sub, 'position': pos, 'rating': rat},
            'goals': {'total': gol, 'assists': ass, 'conceded': conc}, 'cards': {'yellow': 0, 'red': 0}}]}


class Fake:
    n = 0

    def get(self, path, **q):
        self.n += 1
        if path == '/fixtures':
            return {'response': [fx(1, 1, INT, MIL, '2026-08-23T18:45:00+00:00', 'FT', 2, 1), fx(2, 1, ROM, LAZ, '2026-08-23T16:00:00+00:00', 'FT', 0, 0),
                                 fx(3, 2, MIL, ROM, '2026-08-30T18:45:00+00:00', 'NS'), fx(4, 2, LAZ, INT, '2026-08-30T16:00:00+00:00', 'NS')]}
        if path == '/standings':
            return {'response': [{'league': {'standings': [[{'rank': 1, 'team': {'name': 'Inter'}}, {'rank': 2, 'team': {'name': 'AS Roma'}},
                                                             {'rank': 3, 'team': {'name': 'Lazio'}}, {'rank': 4, 'team': {'name': 'AC Milan'}}]]}}]}
        if path == '/fixtures/players':
            if q['fixture'] == 1:
                return {'response': [{'team': {'id': 505}, 'players': [fpl(10, 90, False, 2, 0), fpl(11, 90, False, pos='G', rat='6.8', conc=1)]},
                                     {'team': {'id': 489}, 'players': [fpl(20, 20, True, 1, 0)]}]}
            return {'response': [{'team': {'id': 497}, 'players': [fpl(30, 90, False, pos='G', conc=0)]}]}
        if path == '/injuries':
            return {'response': [{'player': {'id': 20, 'type': 'Missing Fixture', 'reason': 'Muscle Injury'}, 'fixture': {'date': '2026-08-30T18:45:00+00:00'}}]}
        if path == '/coachs':
            return {'response': [{'lastname': 'Chivu', 'career': [{'team': {'id': q['team']}, 'end': None}]}]}
        raise AssertionError(path)

    def tutte(self, path, **q):
        assert path == '/players'
        return [pl(10, 'L. Martinez', 'Attacker', INT, 1, 1, 90, 2, 0, ps=1), pl(11, 'Y. Sommer', 'Goalkeeper', INT, 1, 1, 90, 0, 0, conc=1),
                pl(20, 'R. Leao', 'Attacker', MIL, 1, 0, 20, 1, 0), pl(30, 'M. Svilar', 'Goalkeeper', ROM, 1, 1, 90, 0, 0)]


def main():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'statistiche.json')
        R = S.aggiorna(p, log=lambda *a: None, api=Fake(), get=lambda u: {'matches': []}, oggi=dt.datetime(2026, 8, 25, tzinfo=dt.timezone.utc))
        assert R['stagione'] == 2026, R['stagione']
        assert R['classifica'][0] == 'inter', R['classifica']  # calcolata dai risultati
        assert R['partite']['1'][0][:2] == ['roma', 'lazio'] and R['partite']['1'][1][4] == '2-1', R['partite']['1']
        assert R['infortuni'] == {'20': ['out', 'Muscle Injury']} or R['infortuni'] == {20: ['out', 'Muscle Injury']}, R['infortuni']
        assert R['u5']['10'][0][:5] == [1, 90, 1, 2, 0], R['u5']['10']
        P = S.per_pagina(json.load(open(p)))
        row = {r[0]: r for r in P['p']}
        C = {c: i for i, c in enumerate(P['cols'])}
        assert row[10][C['sq']] == 'INT' and row[10][C['rig']] == 1 and row[10][C['gol']] == 2
        assert row[30][C['cs']] == 1 and row[11][C['cs']] == 0, (row[30], row[11])
        assert abs(row[10][C['fm']] - (7.0 + 6)) < 1e-6, row[10]
        assert P['x']['20']['st'] == 'out' and P['x']['20']['p'] == 0
        assert P['x']['10']['ult5'] == 'T90' and P['x']['10']['voti5'] == '7,2/13,2', P['x']['10']
        assert P['x']['11']['voti5'] == '6,8/5,8', P['x']['11']
        assert S.club_key('Hellas Verona') == 'verona' and S.club_key('AC Milan') == 'milan' and S.club_key('Como 1907') == 'como'
        assert S.prob_gioca([], 0, None, 'tit') == (100, 'tit')
    # cognome per notizie e mercato: coi nomi completi di football-data si toglie il primo nome, i doppi restano interi
    assert S.cognome_cmp('Donyell Malen', True) == 'Malen'
    assert S.cognome_cmp('Giovanni Di Lorenzo', True) == 'Di Lorenzo'
    assert S.cognome_cmp('L. Martínez', False) == 'Martínez' and S.cognome_cmp('Martinez L.', False) == 'Martinez'
    assert S.PCOLS[-1] == 'cg'
    print('test_statistiche ok')


main()
