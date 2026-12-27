"""Check an English Allegro 16.6 summary and optionally compare simple IPC/PST pins."""
import argparse
import json
import re
from pathlib import Path


def require(condition, error):
    if not condition:
        raise ValueError(error)


def summary(path):
    lines = [s.strip() for s in Path(path).read_bytes().decode('ascii', 'replace').splitlines()]

    def field(label, pattern=r'([0-9]+)'):
        rows = [s.split(':', 1)[1].strip() for s in lines if s.startswith(label + ':')]
        match = len(rows) == 1 and re.fullmatch(pattern, rows[0])
        require(match, 'Missing, duplicate or malformed field: ' + label)
        return match.groups()

    def rats(label):
        a, b, total = map(int, field(label, r'W/Rats\((\d+)\)\s+No/Rats\((\d+)\)\s+Total\((\d+)\)'))
        require(a + b == total, 'Inconsistent counts: ' + label)
        return total

    counts = {key: int(field(label)[0]) for key, label in (
        ('drc_errors', 'DRC Errors'), ('shorts', 'Short DRC'), ('waived', 'Waived DRC'),
        ('dangling', 'Dangling Connections (See logfile)'))}
    counts['missing'] = rats('Missing Connections')
    _, stale = field('Dynamic shapes', r'Total\((\d+)\)\s+Out_of_date\((\d+)\)')
    counts['stale_shapes'] = int(stale)
    placed, counts['unplaced'], parts = map(int, field(
        'Components', r'Placed\((\d+)\)\s+Unplaced\((\d+)\)\s+Total\((\d+)\)'))
    pins = field('Pins', r'W/Rats\((\d+)\)\s+No/Rats\((\d+)\)\s+Unused\((\d+)\)\s+Unplaced\((\d+)\)\s+Total\((\d+)\)')
    counts['unplaced_pins'] = int(pins[3])
    require(sum(map(int, pins[:4])) == int(pins[4]), 'Inconsistent pin totals')
    require(placed + counts['unplaced'] == parts, 'Inconsistent placement totals')
    total, routed, nets = rats('Connections'), rats('Already Connected'), rats('Nets')
    require(routed + counts['missing'] == total, 'Inconsistent connection totals')
    percent = field('Connection Completion', r'W/Rats\(\d+(?:\.\d+)?%\)\s+No/Rats\(\d+(?:\.\d+)?%\)\s+Total\((\d+(?:\.\d+)?)%\)')[0]
    current = field('DRC State', r'(.+)')[0] == 'UP TO DATE'
    ok = (current and not any(counts.values()) and routed == total > 0 and float(percent) == 100
          and placed == parts > 0 and nets > 0 and int(pins[0]) + int(pins[1]) > 0)
    return dict(counts, unused_pins=int(pins[2]), passed=ok, drc_current=current, connections=total, connected=routed,
                completion_pct=float(percent), parts=parts, nets=nets, net_pins=int(pins[0]) + int(pins[1]))


def ipc(path):
    rows = [s.rstrip() for s in Path(path).read_bytes().splitlines() if s.strip() and not s.startswith(b'C')]
    require(rows and rows.pop() == b'999', 'Missing IPC end record')
    require(rows.count(b'P  VER IPC-D-356A') == 1, 'Expected IPC-D-356A')
    pins = {}
    for row in rows:
        if row == b'P  VER IPC-D-356A' or re.match(rb'P  (JOB|TITLE|CODE|UNITS|NUM|REV)\b', row):
            continue
        line = row.decode('ascii')
        net, ref, pin = line[3:17].rstrip(), line[20:26].rstrip(), line[27:31].rstrip()
        require(line[:3] in ('317', '327') and line[17:20] == '   ' and line[26:27] == '-'
                and re.fullmatch(r'[A-Za-z0-9_]+', net) and re.fullmatch(r'[A-Za-z]+\d+', ref)
                and pin.isdigit() and re.fullmatch(r'[M ](?:D\d{4}P| {6})A\d\dX[+-]\d{6}Y[+-]\d{6}'
                                                    r'X\d{4}Y(?:\d{4}| {4})(?:R\d{3}| {4}) S\d', line[31:]),
                'Unsupported IPC record or pin encoding')
        require((ref, pin) not in pins, 'Duplicate IPC pin')
        pins[ref, pin] = net
    require(pins, 'No IPC pins')
    return pins


def pst(path):
    rows = [s.strip() for s in Path(path).read_text(encoding='ascii').splitlines() if s.strip()]
    require(rows[:1] == ['FILE_TYPE = EXPANDEDNETLIST;'] and rows[-1:] == ['END.'], 'Invalid PST envelope')
    pins, nets, sheets = {}, set(), set()
    i = 1
    while i < len(rows) - 1:
        name = re.fullmatch(r"'([A-Za-z0-9_]{1,14})'", rows[i+1])
        require(rows[i] == 'NET_NAME' and name and name[1] not in nets, 'Unsupported or duplicate PST net')
        net = name[1]
        nets.add(net)
        sheet = re.fullmatch(r"'(@[\w.-]+\.SCH\(\w+\)):" + net + r"':", rows[i+2], re.I)
        require(sheet and rows[i+3].upper() == f"C_SIGNAL='{sheet[1]}:{net}';".upper(), 'Unsupported PST signal')
        sheets.add(sheet[1])
        i += 4
        require(len(sheets) == 1 and rows[i].startswith('NODE_NAME'), 'Unsupported hierarchy or empty PST net')
        while rows[i].startswith('NODE_NAME'):
            node = re.fullmatch(r'NODE_NAME\s+([A-Za-z]+\d{1,5})\s+(\d{1,4})', rows[i])
            require(node and re.fullmatch("'" + re.escape(sheet[1]) + r":INS\d+@[\w.]+\(CHIPS\)':", rows[i+1])
                    and rows[i+2] == f"'{node[2]}':;", 'Unsupported PST node or pin encoding')
            require(node.groups() not in pins, 'Duplicate PST pin')
            pins[node.groups()] = net
            i += 3
    require(pins, 'No PST pins')
    return pins


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.error = lambda _: require(False, 'Invalid arguments, use --help')
    parser.add_argument('summary')
    parser.add_argument('--ipc')
    parser.add_argument('--pst')
    args = parser.parse_args()
    require((args.ipc is None) == (args.pst is None), 'Supply --ipc and --pst together')
    result = summary(args.summary)
    result['pin_check'] = 'skipped'
    if args.ipc is not None:
        actual, expected = ipc(args.ipc), pst(args.pst)
        mismatches = sum(actual.get(k) != expected.get(k) for k in actual.keys() | expected.keys())
        match = (not mismatches and result['unused_pins'] == 0 and len(actual) == result['net_pins'] and len(set(actual.values())) == result['nets']
                 and len({ref for ref, _ in actual}) == result['parts'])
        result.update(pin_check='passed' if match else 'failed', ipc_pins=len(actual),
                      pst_pins=len(expected), mismatches=mismatches, passed=result['passed'] and match)
    print(json.dumps(result))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, UnicodeError, IndexError, ValueError) as exc:
        reason = str(exc) if type(exc) is ValueError else 'Unreadable input, unsupported encoding or truncated record'
        print(json.dumps(dict(passed=False, error=reason)))
        raise SystemExit(2)
