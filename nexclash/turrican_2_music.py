"""Turrican II: the Atari ST score as a menu choice (NXC 1.4, "ST music"). Chris Huelsbeck's music, ST conversion by
Jochen Hippel, from the SNDH archive's rip (Grazey, 29 subtunes), on the Next's second AY chip (TurboSound), the
game's own sound effects kept on the first; the ST's digidrums as samples on the DACs, timed by the Copper.

Inputs (record): the SNDH file and its trace (`trace`, made once with psgplay, which emulates the ST: the YM
registers after each 50 Hz play call, the MFP timer A drum starts and stops, and the drum samples the timer A
handler writes into channel C's volume). The build converts the YM frames to the Next's AY (periods rescaled from
the ST's 2,002,653 Hz to the Next's 28 MHz / 16), splits each tune into 8 streams (three period deltas, three
volume and mixer bytes, the noise and envelope registers, the drum events), packs each with a small LZ whose window
the player keeps in RAM, and lays the streams, the samples and the player into banks the clash fix build lists and
never uses (games/turrican_2.md "Round 9").
"""
import hashlib
import json
import struct
from pathlib import Path

SNDH_MD5 = '3d70ccb4482bd4680400c294934b9df0'      # Mad_Max/Games/Turrican_2.sndh (SNDH ID 2221)
TRACE = 'turrican_2_st_trace.bin'
ST_CLOCK = 2002653.0                    # the ST's PSG clock (8010613 Hz / 4), as psgplay emulates it
AY_CLOCK = 1750000.0                    # the Next's AY clock: 28 MHz / 16 (zxnext_top.vhd)
FPS = 50                                # the ST's replay rate (MFP timer C / 4) and the player's tick (the CTC)

# The tunes the patch carries: (SNDH subtune, what it is on the ST, loop frame or None to play once, then tune).
# Where each plays on the ST: the longplays.org Atari ST longplay 006 (64 min, the whole game), each 5 s window's
# chroma matched against all 29 subtunes' psgplay renders, the scenes read from its frames (mm:ss in it): 29 at every
# world's loading screen (8:52, 17:02, 25:52, 35:41, 42:07); 1 1.1 (9:09); 3 1.2 (12:48); 8 2.1 (17:16); 14 then 12
# 2.2 (21:15, 21:23); 15 3.1 (26:02); 17 3.2 (29:42); 20 3.3 (34:01); 21 4.1 (35:54); 23 4.2 (37:27); 28 world 5's
# first part (42:30), 24 its second (51:09, the level timer running on: the Spectrum's 5.2); 26 the game complete
# bonus (54:14). Not carried: 2 and 4 (1.1's and 1.2's mid-level bosses), 5 (world 1's end boss), 10 (2.1's blue
# cave, 17:31-19:19), 9 and 11 (2.1's and 2.2's bosses), 18 and 19 (3.2's and 3.3's), 25 (the final boss); 6, 7, 13,
# 16, 22, 27 not heard in the longplay. The ST's title music is sampled (not in the SNDH): the title plays 29.
TUNES = (
    (29, 'start of game, world loading', 0, None),
    (1, 'world 1, level 1', 0, None),
    (3, 'world 1, level 2', 0, None),
    (8, 'world 2, level 1', 0, None),
    (14, 'world 2, level 2 opening', None, 12),
    (12, 'world 2, level 2', 0, None),
    (15, 'world 3, level 1', 0, None),
    (17, 'world 3, level 2', 0, None),
    (20, 'world 3, level 3', 157, None),
    (21, 'world 4, level 1', 0, None),
    (23, 'world 4, level 2', 0, None),
    (28, 'world 5, level 1', 0, None),
    (24, 'world 5, level 2', 0, None),
    (26, 'game complete', None, 29),
)
TITLE_SUB, END_SUB = 29, 26
LEVEL_SUB = {2: 1, 3: 3, 4: 8, 5: 14, 6: 15, 7: 17, 8: 20, 9: 21, 10: 23, 11: 28, 12: 24}   # tape flag -> subtune
STREAMS = 8                             # per segment: period deltas A B C (2 bytes a frame), volume|mixer A B C,
STREAM_BYTES = (2, 2, 2, 1, 1, 1, 4, 1)  # noise / envelope period / shape (4), drum event (1)
WINDOW = 2048                           # LZ window: each stream's ring in the player's ring pages
LZ_MIN = 3

# The Next FPGA's YM level table (ym2149.vhd volTableYm, 32 steps): the ST's YM plays a fixed volume v at step 2v+1.
YM_LEVEL = (0.000000, 0.003922, 0.003922, 0.007843, 0.007843, 0.011765, 0.011765, 0.015686, 0.023529, 0.027451,
            0.035294, 0.039216, 0.047059, 0.054902, 0.066667, 0.074510, 0.090196, 0.105882, 0.125490, 0.145098,
            0.172549, 0.207843, 0.243137, 0.278431, 0.329412, 0.400000, 0.466667, 0.533333, 0.631373, 0.752941,
            0.878431, 1.000000)


# ---------------------------------------------------------------------------------------------------------------
# The trace (made once; psgplay is not needed for a build)
# ---------------------------------------------------------------------------------------------------------------
_REG = {'plo_a': 0, 'phi_a': 1, 'plo_b': 2, 'phi_b': 3, 'plo_c': 4, 'phi_c': 5, 'noise': 6, 'iomix': 7,
        'level_a': 8, 'level_b': 9, 'level_c': 10, 'plo_env': 11, 'phi_env': 12, 'shape': 13}


def _parse(path):
    """A psgplay trace (--trace=psg,mfp,wch,irq) -> (writes before the first play call, frames): each frame the
    YM writes and timer A control writes in order, tagged by context ('A' inside the timer A handler)."""
    frames, cur, pre, stack = [], None, [], []
    for line in open(path):
        f = line.split()
        if not f:
            continue
        kind = f[0]
        if kind == 'wch' and f[-1] == 'play':
            cur = []
            frames.append(cur)
            continue
        if kind == 'irq':
            what = ' '.join(f[f.index('vector') + 3:]) if 'vector' in f else ''
            if f[3] == 'ack':
                stack.append(what)
            elif f[3] == 'ret' and stack:
                stack.pop()
            continue
        ctx = 'A' if stack and stack[-1].endswith('timer A') else 'play'
        if kind == 'psg' and f[3] == 'wr' and f[-1] in _REG:
            v = int(f[5][:2], 16) if f[4] == 'u16' else int(f[5], 16)
            (cur if cur is not None else pre).append((_REG[f[-1]], v, ctx))
        elif kind == 'mfp' and f[3] == 'wr' and f[-1] == 'tacr' and cur is not None:
            cur.append(('tacr', int(f[5], 16), ctx))
    return pre, frames


def trace_tune(path, nframes):
    """One subtune's trace -> {'frames': [16 bytes: R0-R15 after the play call, R13 0xFF when not written, R10 0 in a
    frame where a drum plays on channel C], 'events': [0 none, k: drum sample k starts (from 1), 0xFF: stopped],
    'samples': [[R10 values the timer A handler wrote]]}."""
    pre, frames = _parse(path)
    if len(frames) < nframes:
        raise ValueError('%s: %d frames traced, %d wanted' % (path, len(frames), nframes))
    state = [0] * 16
    for r, v, _ in pre:
        if isinstance(r, int):
            state[r] = v
    rows, seqs, cur = [], [], None
    for i, fr in enumerate(frames[:nframes]):
        w13, drum = False, cur is not None
        for r, v, ctx in fr:
            if r == 'tacr':
                if ctx == 'play' and v:
                    cur = []
                    seqs.append((i, cur))
                    drum = True
                elif ctx == 'play':
                    if cur is not None:
                        seqs.append((i, None))
                    cur = None
                else:
                    cur = None
            elif ctx == 'A':
                if cur is not None:
                    cur.append(v)
                drum = True
            else:
                state[r] = v
                w13 = w13 or r == 13
        row = list(state)
        if drum:
            row[10] = 0
        row[13] = state[13] if w13 else 0xFF
        row[14] = row[15] = 0
        rows.append(bytes(row))
    samples = []
    for _, s in sorted((t for t in seqs if t[1]), key=lambda t: -len(t[1])):
        if not any(c[:len(s)] == s for c in samples):
            samples.append(list(s))
    ev = [0] * nframes
    for i, s in seqs:
        if s is None or not s:
            ev[i] = ev[i] or 0xFF
            continue
        ev[i] = 1 + next(k for k, c in enumerate(samples) if c[:len(s)] == s)
    return {'frames': rows, 'events': ev, 'samples': samples}


def frms(sndh):
    """The SNDH header's FRMS tag: each subtune's length in frames."""
    i = sndh.index(b'FRMS') + 4
    j = sndh.index(b'##') + 2
    n = int(sndh[j:j + 2])                  # '##' and the subtune count in two digits
    return [struct.unpack('>I', sndh[i + 4 * k:i + 4 * k + 4])[0] for k in range(n)]


def trace(sndh_path, psgplay, out):
    """Write the trace file from the SNDH: psgplay (github.com/frno7/psgplay, 6f1c39f, with --trace limited to the
    --track it is given: disassemble.c's subtune loop) per subtune, each traced for its FRMS length. -> out"""
    import subprocess
    import tempfile
    raw = Path(sndh_path).read_bytes()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Turrican_2.sndh (MD5 %s)' % SNDH_MD5)
    lengths = frms(raw)
    blob, head = bytearray(), {}
    for sub, n in enumerate(lengths, 1):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / 't.txt'
            subprocess.run([psgplay, '--trace=psg,mfp,wch,irq', '--length=%d' % (n // FPS + 4), '-t', str(sub),
                            '--trace-output=%s' % t, str(sndh_path)], check=True)
            tune = trace_tune(t, n)
        head[sub] = {'at': len(blob), 'frames': n, 'samples': [len(s) for s in tune['samples']]}
        blob += b''.join(tune['frames']) + bytes(tune['events'])
        for s in tune['samples']:
            blob += bytes(s)
    hj = json.dumps(head, sort_keys=True).encode()
    Path(out).write_bytes(b'T2ST1\n' + struct.pack('<I', len(hj)) + hj + bytes(blob))
    return Path(out)


def load_trace(path):
    """The trace file -> {subtune: {'frames', 'events', 'samples'}}."""
    raw = Path(path).read_bytes()
    if raw[:6] != b'T2ST1\n':
        raise ValueError('%s: not a Turrican II ST trace' % path)
    n = struct.unpack('<I', raw[6:10])[0]
    head = json.loads(raw[10:10 + n])
    blob = raw[10 + n:]
    out = {}
    for sub, h in head.items():
        p, f = h['at'], h['frames']
        frames = [blob[p + 16 * k:p + 16 * k + 16] for k in range(f)]
        p += 16 * f
        events = list(blob[p:p + f])
        p += f
        samples = []
        for ln in h['samples']:
            samples.append(list(blob[p:p + ln]))
            p += ln
        out[int(sub)] = {'frames': frames, 'events': events, 'samples': samples}
    return out


# ---------------------------------------------------------------------------------------------------------------
# YM to the Next's AY, the streams, the LZ
# ---------------------------------------------------------------------------------------------------------------
def _scale(p, k, lo, hi):
    return max(lo, min(hi, int(round(p * k)))) if p else 0


def ym_to_ay(frames):
    """16-byte YM frames -> 14-byte AY frames for the Next: tone, noise and envelope periods rescaled to the Next's
    clock; mixer (tone and noise bits), volumes and envelope shape copied (R13 0xFF: not written)."""
    k = AY_CLOCK / ST_CLOCK
    out = []
    for fr in frames:
        r = bytearray(14)
        for ch in range(3):
            tp = _scale(fr[2 * ch] | (fr[2 * ch + 1] & 15) << 8, k, 1, 4095)
            r[2 * ch], r[2 * ch + 1] = tp & 0xFF, tp >> 8
            r[8 + ch] = fr[8 + ch] & 0x1F
        r[6] = _scale(fr[6] & 31, k, 1, 31)
        r[7] = fr[7] & 0x3F
        ep = _scale(fr[11] | fr[12] << 8, k, 1, 65535)
        r[11], r[12] = ep & 0xFF, ep >> 8
        r[13] = 0xFF if fr[13] == 0xFF else fr[13] & 15
        out.append(bytes(r))
    return out


def streams(ay, events):
    """AY frames and drum events of one segment -> 8 byte strings (STREAM_BYTES a frame each). The period deltas
    start from 0, so a segment decodes from its own start (the loop restarts it)."""
    out = [bytearray() for _ in range(STREAMS)]
    prev = [0, 0, 0]
    for f, e in zip(ay, events):
        for c in range(3):
            p = f[2 * c] | f[2 * c + 1] << 8
            out[c] += ((p - prev[c]) & 0xFFFF).to_bytes(2, 'little')
            prev[c] = p
            out[3 + c].append(f[8 + c] | ((f[7] >> c) & 1) << 5 | ((f[7] >> (c + 3)) & 1) << 6)
        out[6] += bytes((f[6], f[11], f[12], f[13]))
        out[7].append(e)
    return [bytes(s) for s in out]


def unstream(ss, n):
    """The inverse, for the checks: 8 streams -> n AY frames (14 bytes) and the events."""
    prev, frames = [0, 0, 0], []
    for i in range(n):
        r = bytearray(14)
        mix = 0
        for c in range(3):
            prev[c] = (prev[c] + (ss[c][2 * i] | ss[c][2 * i + 1] << 8)) & 0xFFFF
            r[2 * c], r[2 * c + 1] = prev[c] & 0xFF, prev[c] >> 8
            v = ss[3 + c][i]
            r[8 + c] = v & 0x1F
            mix |= (v >> 5 & 1) << c | (v >> 6 & 1) << (c + 3)
        r[7] = mix
        r[6], r[11], r[12], r[13] = ss[6][4 * i:4 * i + 4]
        frames.append(bytes(r))
    return frames, list(ss[7][:n])


def lz_encode(data, window=WINDOW):
    """Byte LZ: token t < 0x80: t + 1 literal bytes follow; t >= 0x80: copy (t & 0x7F) + 3 bytes from distance d
    (2 bytes, little endian, 1 to window) back in the output. Greedy longest match, hash chains."""
    n, out, lits = len(data), bytearray(), bytearray()
    heads, prev = {}, [-1] * n
    maxlen = 0x7F + LZ_MIN

    def flush():
        for k in range(0, len(lits), 128):
            run = lits[k:k + 128]
            out.append(len(run) - 1)
            out.extend(run)
        lits.clear()

    def insert(j):
        if j + 2 < n:
            key = data[j:j + 3]
            prev[j] = heads.get(key, -1)
            heads[key] = j
    i = 0
    while i < n:
        bl = bd = 0
        if i + 2 < n:
            j, steps = heads.get(data[i:i + 3], -1), 0
            while j >= 0 and i - j <= window and steps < 512:
                ln = 0
                while i + ln < n and ln < maxlen and data[j + ln] == data[i + ln]:
                    ln += 1
                if ln > bl:
                    bl, bd = ln, i - j
                    if ln == maxlen:
                        break
                j, steps = prev[j], steps + 1
        if bl >= LZ_MIN:
            flush()
            out.append(0x80 | (bl - LZ_MIN))
            out += bd.to_bytes(2, 'little')
            for k in range(bl):
                insert(i + k)
            i += bl
        else:
            lits.append(data[i])
            insert(i)
            i += 1
    flush()
    return bytes(out)


def lz_decode(enc, count, window=WINDOW):
    """The player's decoder in Python, with its ring: -> count bytes."""
    ring, pos, out, p = bytearray(window), 0, bytearray(), 0
    lit = match = src = 0
    while len(out) < count:
        if not lit and not match:
            t = enc[p]
            p += 1
            if t < 0x80:
                lit = t + 1
            else:
                match = (t & 0x7F) + LZ_MIN
                src = (pos - (enc[p] | enc[p + 1] << 8)) & (window - 1)
                p += 2
        if lit:
            b = enc[p]
            p += 1
            lit -= 1
        else:
            b = ring[src]
            src = (src + 1) & (window - 1)
            match -= 1
        ring[pos] = b
        pos = (pos + 1) & (window - 1)
        out.append(b)
    return bytes(out)


def drum_dac(sample, gain):
    """A drum sample (the 4-bit levels the ST's timer A wrote) -> DAC bytes: the YM's level times gain, 0 at level 0
    as the player's rest (NR 0x2D = 0), so a drum starts and ends with no step the ST does not have."""
    return bytes(min(255, int(round(gain * YM_LEVEL[2 * v + 1]))) if v else 0 for v in sample)


def tunes(tr):
    """{subtune: {'segments': [(frames, [8 streams])], 'loop': segment index to loop to or None, 'next': subtune or
    None, 'samples': [global sample ids for the tune's own 1..k]}, plus the samples list (unique R10 sequences)."""
    out, samples = {}, []
    for sub, desc, loop, nxt in TUNES:
        t = tr[sub]
        ay = ym_to_ay(t['frames'])
        ids = []
        for s in t['samples']:
            if s not in samples:
                samples.append(s)
            ids.append(samples.index(s) + 1)
        ev = [e if e in (0, 0xFF) else ids[e - 1] for e in t['events']]
        if any(e not in (0, 0xFF) and e > 250 for e in ev):
            raise ValueError('Turrican II ST music: too many drum samples')
        n = len(ay)
        if loop is None or loop == 0:
            segs = [(n, streams(ay, ev))]
        else:
            segs = [(loop, streams(ay[:loop], ev[:loop])), (n - loop, streams(ay[loop:], ev[loop:]))]
        out[sub] = {'segments': segs, 'loop': None if loop is None else len(segs) - 1, 'next': nxt, 'desc': desc}
    return out, samples


# ---------------------------------------------------------------------------------------------------------------
# The pages: the player and its tables, the rings, the streams and samples (in banks the build lists, never paged by
# the game: 128K banks 1, 3 and 4 and 6, and the tape blocks' pages after each block's last byte)
# ---------------------------------------------------------------------------------------------------------------
DATA_PAGES = (2, 3, 7, 8, 9)            # banks 1, 3 (high), 4
LINES = 311                             # a 128K frame's lines (the Copper's and NR 0x1E/0x1F numbering)
DRUM_GAIN = 85                          # a sample's YM level 1.0 on DACs A and D: the gain whose OverSpec captures of the
                                        # title and level 1 measured closest to psgplay's ST (Round 9: 30 to 255 tried)


def copper(slots):
    """The Copper list: per slot a WAIT for its line and place (8 pixels; places to 47 only, which every core
    meets), a MOVE to NR 0x2D (DACs A and D) at rest (0); then a HALT. -> (bytes, line -> the first slot not yet
    run)."""
    out, first = bytearray(), []
    for j in range(slots):
        t = j * LINES / slots
        line = int(t)
        place = max(0, min(47, int(round(((t - line) * 456 - 12) / 8))))
        first.append(line)
        out += bytes((0x80 | place << 1 | line >> 8, line & 0xFF, 0x2D, 0))
    out += b'\xFF\xFF'
    l2s = bytearray(320)
    for ln in range(320):
        n = sum(1 for f in first if f < ln)
        l2s[ln] = n if n < slots else 0
    return bytes(out), bytes(l2s)


def place(items, frags):
    """First fit, largest first: items {key: bytes} into fragments [(page, start, end)]. -> {key: (page, offset)}"""
    free = [list(f) for f in frags]
    at = {}
    for key, data in sorted(items.items(), key=lambda kv: -len(kv[1])):
        for f in free:
            if f[2] - f[1] >= len(data):
                at[key] = (f[0], f[1])
                f[1] += len(data)
                break
        else:
            raise ValueError('Turrican II ST music: no room for %s (%d bytes)' % (key, len(data)))
    return at


def pages(trace_path, sym, code, tails):
    """-> ({page: bytes}, report): MU_PAGE (code, tune table, sample table, Copper list, line table), the rings'
    pages (zero), the data pages and the tails' bytes [(page, start)] the streams and samples fill (pages given
    whole: the tails' pages with their first bytes zero, for the caller to merge)."""
    tr = load_trace(trace_path)
    tunes_, samples = tunes(tr)
    order = [t[0] for t in TUNES]
    if order.index(TITLE_SUB) + 1 != sym['MU_T_TITLE'] or order.index(END_SUB) + 1 != sym['MU_T_END']:
        raise ValueError('Turrican II ST music: the player\'s tune numbers are not TUNES\' order')
    items = {}
    for sub, t in tunes_.items():
        for si, (n, ss) in enumerate(t['segments']):
            for k, s in enumerate(ss):
                enc = lz_encode(s)
                if lz_decode(enc, len(s)) != s:
                    raise ValueError('Turrican II ST music: subtune %d stream %d does not decode' % (sub, k))
                items[(sub, si, k)] = enc
    dac = {i + 1: drum_dac(s, DRUM_GAIN) for i, s in enumerate(samples)}
    for i, d in dac.items():
        items[('drum', i)] = d
    frags = [(p, 0, 8192) for p in DATA_PAGES] + [(p, s, 8192) for p, s in tails]
    at = place(items, frags)
    out = {p: bytearray(8192) for p in DATA_PAGES + (sym['MU_PAGE'], sym['MU_RINGA'], sym['MU_RINGB'])}
    for p, _ in tails:
        out.setdefault(p, bytearray(8192))
    for key, (p, o) in at.items():
        out[p][o:o + len(items[key])] = items[key]
    mu = out[sym['MU_PAGE']]
    if len(code) > sym['MU_TABLES']:
        raise ValueError('Turrican II ST music: the player reaches its tables')
    mu[:len(code)] = code
    if len(TUNES) > 16 or len(samples) > 32:
        raise ValueError('Turrican II ST music: more tunes or samples than the tables hold')
    for ti, (sub, _, loop, nxt) in enumerate(TUNES):
        t = tunes_[sub]
        e = bytearray(sym['MU_TSIZE'])
        e[0] = 0xFF if t['loop'] is None else t['loop']
        e[1] = 0 if nxt is None else order.index(nxt) + 1
        e[2] = len(t['segments'])
        for si, (n, ss) in enumerate(t['segments']):
            seg = bytearray(n.to_bytes(2, 'little'))
            for k in range(STREAMS):
                p, o = at[(sub, si, k)]
                seg += bytes((p,)) + (0xA000 + o).to_bytes(2, 'little')
            e[3 + 26 * si:3 + 26 * si + 26] = seg
        mu[sym['MU_TUNES'] + ti * sym['MU_TSIZE']:sym['MU_TUNES'] + (ti + 1) * sym['MU_TSIZE']] = e
    for i, d in dac.items():
        p, o = at[('drum', i)]
        mu[sym['MU_SAMP'] + 5 * (i - 1):sym['MU_SAMP'] + 5 * i] = bytes((p,)) + (0xA000 + o).to_bytes(2, 'little') + \
            len(d).to_bytes(2, 'little')
    clist, l2s = copper(sym['MU_SLOTS'])
    mu[sym['mu_cbuf']:sym['mu_cbuf'] + len(clist)] = clist
    mu[sym['mu_l2s']:sym['mu_l2s'] + len(l2s)] = l2s
    used = sum(len(v) for v in items.values())
    report = {'tunes': len(TUNES), 'frames': sum(n for t in tunes_.values() for n, _ in t['segments']),
              'stream bytes': sum(len(v) for k, v in items.items() if k[0] != 'drum'),
              'drum samples': len(samples), 'sample bytes': sum(len(v) for v in dac.values()), 'placed': used,
              'room': sum(e - s for _, s, e in frags)}
    return {p: bytes(v) for p, v in out.items()}, report
