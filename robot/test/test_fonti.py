"""Più fonti: unione, disaccordi, classifica calcolata, football-data senza API-Football. Nessuna rete."""
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import fonti, statistiche as S

OF = {'matches': [
    {'round': 'Matchday 1', 'date': '2026-08-22', 'time': '18:30', 'team1': 'FC Internazionale Milano', 'team2': 'AC Monza', 'score': {'ft': [4, 1]}},
    {'round': 'Matchday 1', 'date': '2026-08-23', 'time': '20:45', 'team1': 'AS Roma', 'team2': 'SS Lazio', 'score': {'ft': [1, 1]}},
    {'round': 'Matchday 2', 'date': '2026-08-30', 'time': '15:00', 'team1': 'SS Lazio', 'team2': 'FC Internazionale Milano'}]}


class FakeFD:
    n = 0

    def get(self, path):
        if '/matches' in path:
            return {'matches': [
                {'matchday': 1, 'status': 'FINISHED', 'utcDate': '2026-08-22T16:30:00Z', 'homeTeam': {'name': 'FC Internazionale Milano'}, 'awayTeam': {'name': 'AC Monza'}, 'score': {'fullTime': {'home': 4, 'away': 1}}},
                {'matchday': 1, 'status': 'FINISHED', 'utcDate': '2026-08-23T18:45:00Z', 'homeTeam': {'name': 'AS Roma'}, 'awayTeam': {'name': 'SS Lazio'}, 'score': {'fullTime': {'home': 2, 'away': 1}}},
                {'matchday': 2, 'status': 'TIMED', 'utcDate': '2026-08-30T13:00:00Z', 'homeTeam': {'name': 'SS Lazio'}, 'awayTeam': {'name': 'FC Internazionale Milano'}, 'score': {'fullTime': {'home': None, 'away': None}}}]}
        if '/teams' in path:
            return {'teams': [{'name': 'FC Internazionale Milano', 'squad': [
                {'id': 7, 'name': 'Lautaro Martínez', 'position': 'Offence', 'dateOfBirth': '1997-08-22'},
                {'id': 8, 'name': 'Yann Sommer', 'position': 'Goalkeeper', 'dateOfBirth': '1988-12-17'}]}]}
        if '/scorers' in path:
            return {'scorers': [{'player': {'name': 'Lautaro Martínez'}, 'team': {'name': 'FC Internazionale Milano'}, 'goals': 3, 'assists': 1, 'penalties': 1, 'playedMatches': 2}]}
        raise AssertionError(path)


def main():
    P = fonti.openfootball_partite(2026, get=lambda u: OF)
    assert P['1'][0] == ['inter', 'monza', '2026-08-22T16:30', 'fin', '4-1', None], P['1'][0]  # ora italiana -> UTC
    assert P['2'][0][3] == 'pre' and P['2'][0][4] is None
    FD = fonti.fd_partite(FakeFD(), 2026)
    U, dis, usate = fonti.unisci_partite([('openfootball', P), ('football-data.org', FD)], log=lambda *a: None)
    assert usate == ['football-data.org', 'openfootball']
    rl = [m for m in U['1'] if m[0] == 'roma'][0]
    assert rl[4] == '2-1', rl  # vince la fonte con priorità più alta
    assert any(d['cosa'] == 'risultato' and d['partita'] == 'roma-lazio' for d in dis), dis
    assert fonti.classifica(U)[:2] == ['inter', 'roma'], fonti.classifica(U)
    # robot senza API-Football: calendario unito + rose e marcatori da football-data
    os.environ.pop('APIFOOTBALL_KEY', None)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 's.json')
        R = S.aggiorna(p, log=lambda *a: None, fd=FakeFD(), get=lambda u: OF, oggi=dt.datetime(2026, 8, 25, tzinfo=dt.timezone.utc))
        assert R['fonti'] == ['football-data.org', 'openfootball'], R['fonti']
        lm = [r for r in R['p'] if r[1].startswith('Lautaro')][0]
        assert lm[0] == 10_000_007 and lm[2] == 'A' and lm[3] == 'inter' and lm[7] == 3 and lm[8] == 1, lm
        assert R['classifica'][0] == 'inter'
        pg = S.per_pagina(R)
        assert pg['p'], pg
    # orario provvisorio di football-data (mezzanotte UTC): vale l'orario vero dell'altra fonte, nessun disaccordo
    P, dis, _ = fonti.unisci_partite([('football-data.org', {'30': [['inter', 'milan', '2027-04-11T00:00', 'pre', None, None]]}),
                                  ('openfootball', {'30': [['inter', 'milan', '2027-04-11T18:45', 'pre', None, None]]})], log=lambda *a: None)
    assert P['30'][0][2] == '2027-04-11T18:45' and not dis, (P, dis)
    print('test_fonti ok')


if __name__ == '__main__':
    main()
