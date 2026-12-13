"""Skip a game's manual check (the printed-material question a game asks before it goes on), found by content.

A build option, off by default: the .nex only, never the .z80. Each kind is recognised by its own code, never by the
game's name, and every site checks the bytes on both sides of the change before it writes. Kinds (docs/SDSAVE.md
"Skipping a manual check" lists them with the games proven):

level9_troll - Level 9 question routine (Gnome Ranger's RESTORE troll, reverse engineered 2026-12-12; the same routine
is in Knight Orc, Lancelot and Silicon Dreams, found by the advdb_l9 survey):
  RESTORE asks "Really restore?", then calls the troll routine; the game restores only when that routine leaves v32 = 1.
  The routine draws a question 1..99, prints "page P, line L, word W" of The Gnettlefield Journal and compares the
  reply's dictionary class-12 value with the question number (ifeqvt v15 vQ), three tries, then the game ends.
  The skip is one A-code GOTO (20 rel, 2 bytes) at the routine's first instruction to its own success tail
  (v32 = 1 / RETURN): no question, the restore goes on. The routine is found in any bank by its entry and its tail,
  which must name the same question variables; one that crosses a bank boundary is not found (left as it is).

jsw_grid - Jet Set Willy's colour-code card ("Enter Code at grid location"), kept by most JSW-engine games:
  LD IX,ask / CALL code / JP Z,start / LD IX,again / CALL code / JP Z,start (two tries; then JP 0 or the game's own
  end). The code routine reads four colour keys and returns Z when they match the card. The skip turns the first
  CALL into JP start (C3, the same 3 bytes), so the game starts at once; and, for a snapshot taken while the card
  question waits, the key routine returns Z at once (see jsw_grid). A copy whose first CALL is already gone (a
  cracked or hacked release) is not this shape and is left alone. Most hacks keep the shape but their loader starts
  past it (seen in OverSpec 2026-12-12): the skip changes nothing there.

di_security - Digital Integration's SECURITY CODE sheet (ATF, Bobsleigh): a loader-stage routine prints
  "SECURITY CODE * nnn *", reads three digits in a key loop (POP HL / CALL key / JR NC,loop), checks the answer and
  either goes on (JR Z,+4) or retries (JP C,entry+2) or ends (JP (HL)). The skip turns the key loop's CALL into
  JP to the success tail (the instruction after JP (HL)), which seeds and starts the game exactly as a right answer
  does. The loop is patched, not the entry, because snapshots are often taken while the loop is waiting for keys.

di_softlock - Digital Integration's older SECURITY CODE routine (Night Gunner, alone and in a compilation): prints
  "SECURITY CODE = nnn =", reads digits in a key loop (LD C,3 / LD HL,0 / CALL key / JR NC,-5, then CP 80 (ENTER) /
  digits 0-9 only), on ENTER compares HL with the answer (AND A / SBC HL,DE / JR Z,+8), else DJNZ to ask again or,
  after three tries, LD DE,FFFF / JP 11CB (the ROM's NEW). The skip turns the key loop's CALL into JR to the
  instruction after JP 11CB (the success path a right answer takes) plus a NOP: relative, so no load address is
  needed. As for di_security, the loop is patched so a snapshot waiting for keys goes on too.

padlock_ppw - "type in a word selected from the MANUAL" at PAGE n, PARA n, WORD n (Carrier Command, alone and in
  two compilations; a 128K bank): a subroutine that reads the word in a key loop (CALL key / CP 2 / JR C,-7 / ...),
  compares it (CALL compare / JR NC / XOR A / CP (HL) / RET Z), two tries, then wipes memory (LD HL,4000 / LDIR with
  BC = 0). The skip turns the key loop's CALL into XOR A / RET (+ NOP): the routine returns as a right answer does
  (A = 0, Z). For a snapshot taken while the key routine waits, its wait JR Z,-7 becomes two NOPs, so it returns at
  once and comes back to the key loop.

lenslok_input - a Lenslok routine (ACE's): its caller CALL lenslok / LD A,C / CP 3 / JP Z,game / RST 0, with the
  routine right after it; inside, the code entry reads two letters in a timed key loop and returns NC for the right
  code. The skip turns the caller's CALL into LD C,3 / NOP, so the game starts with no Lenslok; and the code entry
  loop's CALL key into XOR A / RET / NOP, so a snapshot taken inside the Lenslok passes at the code (after the lens
  size and "OK" screens, which still want ENTER / SPACE). A copy whose caller is already changed (a crack) is not
  this shape and is left alone.

lenslok_di - Digital Integration's Lenslok (Tomahawk): the caller LD IX / CALL lenslok / LD A,(tutor) / RRA /
  JR NC / ... / CALL NZ,loader / JP game, where the game's address is not in the JP until the Lenslok writes it
  there (LD HL,JP-3 / INC HL x3 / LD (nn),HL / LD HL,game / LD (nn),HL); the routine (three tries) calls a code
  entry whose timed key loop returns Z for the right code. The skip turns the caller's CALL into JP game (the
  address the Lenslok would have written), and the entry's CALL key into XOR A / RET / NOP for a snapshot taken
  inside the Lenslok (after the lens size screen, which still wants ENTER).

lenslok_fb - Firebird's Lenslok (Elite): a subroutine LD IX / LD IY,5C3A / LD A,2 / CALL 1601 / CALL 0D6B / CALL lens /
  CALL / LD A,(result) / RR A / JR C,its RET (right code) / ... / RST 0 (reset after the last wrong try) / RET, called
  once by the game's loader; its code entry reads two letters in a timed key loop (ROM LAST_K) and returns NC for
  the right code. The skip turns the one CALL of the routine into three NOPs, so the game starts with no Lenslok;
  and the code entry loop's CALL key into XOR A / RET / NOP for a snapshot taken inside the Lenslok (after the lens
  size screen, which still wants ENTER).

iff_code - the IFF code from the manual (F-16 Combat Pilot): "PAGE n, PARAGRAPH n, WORD n", a typed-word loop
  (CALL key twice, CP 0D / JP Z,done, CP 8) and a compare of the word's code against a table entry (POP IX /
  CP L, H, C, B against (IX+2..5)), right: POP BC / wait for ENTER up / RET, wrong: retry. The code sits in the
  screen once loaded from the tape. The skip turns the loop's first CALL key into a JR past the second, and the
  instructions there into POP BC / POP IX / JP right-code path, so the question goes on with no word typed (also
  for a snapshot taken in the key routine).

novella_word - a word from the novella (Starglider, +3 disk): "PAGE n PARAGRAPH n WORD n", a typed-word loop (CALL
  key / CP 0D / CP 5F delete / up to 20 letters), a compare against the coded word, and a right path that writes the
  game's interrupt JP and returns (three goes, then a dead loop). The skip turns the loop's CALL key, and the
  CP 0D / JR Z after it, into a JP to that right path.

access_code - the part-two access code (Army Moves, compiled code): "ACCESS CODE ?", CALL input number / store /
  load / LD HL,(code) / SBC HL,DE / JP Z,right / JP wrong. The skip turns the CALL input into LD HL,(code), so the
  number compared is the code itself: the part-two choice goes straight on.
"""
import re

# The question routine's own shape, the same in Gnome Ranger, Knight Orc, Lancelot and Silicon Dreams (variable
# numbers and gosub forms differ): its entry
#   ifnect vQ2 #0 +n / gosub (01 lo hi or 21 rel) / vQ2 = vQ (09 Q Q2) / vC = #0 / msgc #4200 / msgc #4207
# and, at most 0x60 bytes on, its success tail
#   msgc #4206 / gosub / vQ2 = vQ / vV = #1 / return
# with the same Q and Q2. The skip is GOTO entry -> 'vV = #1' (A-code 20 rel, relative to the offset byte).
L9_ENTRY = re.compile(rb'\x79(?P<q2>[\x00-\xFF])\x00[\x00-\x7F](?:\x01[\x00-\xFF]{2}|\x21[\x00-\xFF])\x09([\x00-\xFF])(?P=q2)'
                      rb'\x48\x00[\x00-\xFF]\x05\x68\x10\x05\x6F\x10', re.S)
L9_TAIL = re.compile(rb'\x05\x6E\x10(?:\x01[\x00-\xFF]{2}|\x21[\x00-\xFF])\x09([\x00-\xFF])([\x00-\xFF])'
                     rb'\x48\x01[\x00-\xFF]\x02', re.S)
L9_REACH = 0x60

# JSW: DD 21 nn nn (LD IX) / CD nn nn (CALL code) / CA s s (JP Z,start), twice, the same start both times.
JSW_ASK = re.compile(rb'\xDD\x21..\xCD..\xCA(..)\xDD\x21..\xCD..\xCA\1', re.S)
# ... and, at most JSW_REACH bytes on, the code routine's key loop over the four grid squares:
# LD IX,attr / CALL key / INC IX x3 / LD A,IXl / CP end / JR NZ,-15 / JR -21
JSW_KEYS = re.compile(rb'\xDD\x21..\xCD(..)\xDD\x23\xDD\x23\xDD\x23\xDD\x7D\xFE.\x20\xF1\x18\xEB', re.S)
JSW_REACH = 0x100
# the key routine it calls (just after it): wait for keys 1-4 up (LD BC,F7FE / IN A,(C) / AND 0F / CP 0F / JR NZ),
# then the wait loop from LD B,BF (ENTER?) that ends JP NZ,<that LD B,BF>
JSW_WAIT = re.compile(rb'\x01\xFE\xF7\xED\x78\xE6\x0F\xFE\x0F\x20\xF5\x06\xBF\xED\x78\xCB\x47\x20', re.S)
JSW_WAIT_LOOP = 11

# Digital Integration: LD C,3 / LD HL,digits / LD B,3 / LD (HL),' ' / DEC HL / DJNZ / INC HL / LD B,3 /
# PUSH HL / LD HL,text / CALL print / POP HL / CALL key / JR NC,-5 (the key loop), and within DI_REACH bytes on
# JR Z,+4 / JP C,entry+2 / JP (HL) with the success tail after it (it starts with a CALL).
DI_ENTRY = re.compile(rb'\x0E\x03\x21..\x06\x03\x36\x20\x2B\x10\xFB\x23\x06\x03\xE5\x21..\xCD..\xE1\xCD..\x30\xFB', re.S)
DI_TAIL = re.compile(rb'\x28\x04\xDA(..)\xE9\xCD', re.S)
DI_REACH = 0x140
DI_LOOP = 0x17                  # the key loop's CALL, from the entry

# DI's older routine: LD C,3 / LD HL,0 / CALL key / JR NC,-5 / CALL get / CP 80 / JR Z,check / INC C / DEC C /
# JR Z,-16 / CP '0' / JR C,-20 / CP '9'+1 / JR NC,-24; at the JR Z target: LD IX,text / CALL print / AND A /
# SBC HL,DE / JR Z,+8 / DJNZ ask / LD DE,FFFF / JP 11CB, the success path right after it.
SL_KEYS = re.compile(rb'\x0E\x03\x21\x00\x00\xCD..\x30\xFB\xCD..\xFE\x80\x28(.)\x0C\x0D\x28\xF0\xFE\x30\x38\xEC'
                     rb'\xFE\x3A\x30\xE8', re.S)
SL_CHECK = re.compile(rb'\xDD\x21..\xCD..\xA7\xED\x52\x28\x08\x10[\x80-\xFF]\x11\xFF\xFF\xC3\xCB\x11', re.S)
SL_LOOP = 5                     # the key loop's CALL, from the match

# Page / paragraph / word question with two tries, then the whole of memory wiped: the key loop
# CALL key / CP 2 / JR C,-7 / JR Z,space / CP 4 / JR C,check / JR NZ,char, and at the check: LD HL,(word) /
# LD A,(len) / AND A / JR Z,+12 / LD B,A / LD DE,typed / CALL compare / JR NC,+3 / XOR A / CP (HL) / RET Z /
# LD HL,tries / DEC (HL) / JP NZ,ask / LD HL,4000 / LD DE,4001 / LD BC,0 / LDIR.
PW_KEYS = re.compile(rb'\xCD..\xFE\x02\x38\xF9\x28.\xFE\x04\x38(.)\x20.', re.S)
PW_CHECK = re.compile(rb'\x2A..\x3A..\xA7\x28\x0C\x47\x11..\xCD..\x30\x03\xAF\xBE\xC8\x21..\x35\xC2..'
                      rb'\x21\x00\x40\x11\x01\x40\x01\x00\x00\xED\xB0', re.S)
# ... and, at most PW_REACH bytes on, the key routine the loop calls: LD HL,flags / BIT 0,(HL) / JR Z,-7 (wait) /
# LD A,(key) / RES 0,(HL) / RET
PW_WAIT = re.compile(rb'\x21..\xCB\x46\x28\xF9\x3A..\xCB\x86\xC9', re.S)
PW_REACH = 0x100

# Lenslok code entry: the two-letter key loop (HALT / timer: LD BC,(t) / DEC BC / LD (t),BC / LD A,B / OR C /
# JR NZ,+5 / CALL / JR out / CALL key / JR Z,loop / RES 5,(HL) / LD A,(LAST_K) / CP ' ' / JR Z,loop / PUSH AF /
# LD A,8F / RST 10 / POP AF / store / count / CP 2 / JR Z,compare / JR loop / SCF / RET) and its compare
# (LD B,n / CALL / LD HL,code / LD DE,typed / LD B,2 / either case / AND A / RET (right) / SCF / RET).
LK_LOOP = re.compile(rb'\x76\xED\x4B..\x0B\xED\x43..\x78\xB1\x20\x05\xCD..\x18.\xCD..\x28\xE8\xCB\xAE\x3A\x08\x5C'
                     rb'\xFE\x20\x28\xDF\xF5\x3E\x8F\xD7\xF1\x2A..\x77\x23\x22..\x3A..\x3C\x32..\xFE\x02\x28\x04'
                     rb'\x18\xC5\x37\xC9\x06.\xCD..\x21..\x11..\x06\x02\x1A\x13\xBE\x28\x05\xC6\x20\xBE\x20\x05'
                     rb'\x23\x10\xF3\xA7\xC9\x37\xC9', re.S)
LK_KEY = 0x13                   # the loop's CALL key, from the HALT
# ... and, at most LK_REACH bytes before it, the Lenslok's caller, the routine starting right after it:
# CALL next / LD A,C / CP 3 (right code) / JP Z,game / RST 0
LK_CALL = re.compile(rb'\xCD..\x79\xFE\x03\xCA..\xC7', re.S)
LK_REACH = 0x800
# Lenslok, Digital Integration's (Tomahawk): the caller LD IX,table / CALL lenslok / LD A,(tutor) / RRA /
# JR NC,game; the routine CALL / CALL / LD B,3 (tries) / PUSH BC / four CALLs / CALL entry / POP BC, returning Z
# for a right code; the entry's key loop LD C,2 / PUSH BC / LD BC,delay / DEC BC / LD A,B / OR C / JR NZ /
# POP BC / CALL key / JR C,got / DJNZ, LD_KEY bytes after the entry's start
LD_CALLER = re.compile(rb'\xDD\x21..\xCD(..)\x3A..\x1F\x30\x2C\xF5', re.S)
LD_ROUTINE = re.compile(rb'\xCD..\xCD..\x06\x03\xC5\xCD..\xCD..\xCD..\xCD..\xCD(..)\xC1', re.S)
LD_LOOP = re.compile(rb'\x0E\x02\xC5\x01..\x0B\x78\xB1\x20\xFB\xC1\xCD..\x38\x0B\x10\xEF', re.S)
LD_KEY = 0x22 + 0x0C
# ... the caller ends CALL NZ,loader / JP game, LD_JP bytes after its LD IX, and the game's address is not in that JP:
# the Lenslok writes it there (LD HL,JP-3 / INC HL x3 / LD (nn),HL / LD HL,game / LD (nn),HL)
LD_JP = 0x3C
LD_SET = re.compile(rb'\x21(..)\x23\x23\x23\x22..\x21(..)\x22', re.S)

# Lenslok, Firebird's (Elite): the routine LD IX,table / LD IY,5C3A / LD A,2 / CALL 1601 / CALL 0D6B / CALL lens /
# CALL / LD A,(result) / RR A / JR C,+2C (to its RET, right code) / ... / RST 0 / RET; its code entry's timed key
# loop (HALT / LD BC,(t) / DEC BC / LD (t),BC / LD A,B / OR C / JR Z,out / CALL key / JR Z,loop / RES 5,(HL) /
# LD A,(LAST_K) / PUSH AF / RST 10 / POP AF / store / count / CP 2 / JR Z,compare / JR loop / SCF / RET) and its
# compare (LD HL,code / LD DE,typed / LD B,2 / either case / AND A / RET (right) / SCF / RET), at most FB_REACH
# bytes after the routine
FB_ROUTINE = re.compile(rb'\xDD\x21..\xFD\x21\x3A\x5C\x3E\x02\xCD\x01\x16\xCD\x6B\x0D\xCD..\xCD..\x3A..\xCB\x1F'
                        rb'\x38\x2C', re.S)
FB_RET = 0x49                   # the routine's RET (the JR C target), from its start; RST 0 just before it
FB_LOOP = re.compile(rb'\x76\xED\x4B..\x0B\xED\x43..\x78\xB1\x28\x22\xCD..\x28\xED\xCB\xAE\x3A\x08\x5C\xF5\xD7\xF1'
                     rb'\x2A..\x77\x23\x22..\x3A..\x3C\x32..\xFE\x02\x28\x04\x18\xD0\x37\xC9\x21..\x11..\x06\x02'
                     rb'\x1A\x13\xBE\x28\x05\xC6\x20\xBE\x20\x05\x23\x10\xF3\xA7\xC9\x37\xC9', re.S)
FB_KEY = 0x0E                   # the loop's CALL key, from the HALT
FB_REACH = 0x800

# IFF code from the manual (F-16 Combat Pilot): "PAGE n, PARAGRAPH n, WORD n" with a typed-word loop LD IX,buf /
# LD B,7 / PUSH BC / CALL key / AND A / JR NZ,-6 / CALL key / AND A / JR Z,-6 / CP 0D / JP Z,done / CP 8 / JR NZ;
# done (IF_DONE bytes on) POP BC; then, at most IF_REACH bytes on, POP IX (the code's table entry) and the compare
# CP L / JR NZ / CP H / JR NZ / CP C / JR NZ / CP B / JR NZ (each against (IX+2..5)) / POP BC / wait for ENTER up /
# RET (right) and POP BC / DEC B / JP NZ,retry / JP again (wrong)
IF_LOOP = re.compile(rb'\xDD\x21..\x06\x07\xC5\xCD..\xA7\x20\xFA\xCD..\xA7\x28\xFA\xFE\x0D\xCA(..)\xFE\x08\x20', re.S)
IF_DONE = 0x58
IF_POPIX = re.compile(rb'\xDD\xE1\x2A..\xED\x4B..\xED\x5B..\xAF', re.S)
IF_CMP = re.compile(rb'\xDD\x7E\x02\xBD\x20\x1D\xDD\x7E\x03\xBC\x20\x17\xDD\x7E\x04\xB9\x20\x11\xDD\x7E\x05\xB8'
                    rb'\x20\x0B\xC1\x01\xFE\xBF\xED\x78\xCB\x47\x28\xF7\xC9\xC1\x05\xC2..\xC3..', re.S)
IF_OK = 0x18                    # the right-code path's POP BC, from the compare's start
IF_REACH = 0x100

# Word from the novella (Starglider +3): the typed-word loop CALL key / CP 0D / JR Z,check / CP 5F / JR Z,delete /
# CP 20 / JR C,loop / LD B,A / LD A,(len) / CP 14 / JR Z,loop; NV_CMP bytes on, the compare LD DE,typed /
# LD A,(HL) / INC HL / LD B,A / LD A,(DE) / CP (HL) / JR NZ,wrong / INC HL / INC DE / DJNZ / LD A,(DE) / CP 20 /
# JR Z,right / CP A4 / JR Z,right / JR wrong; right (NV_OK bytes on) LD HL,jp / LD DE,vector / LD BC,3 / LDIR / EI /
# RET, the LD HL its own JP right after the RET
NV_LOOP = re.compile(rb'\xCD..\xFE\x0D\x28\x2C\xFE\x5F\x28\x1A\xFE\x20\x38\xF1\x47\x3A..\xFE\x14\x28\xE9', re.S)
NV_CMP = 0x69
NV_CMPS = re.compile(rb'\x11..\x7E\x23\x47\x1A\xBE\x20\x21\x23\x13\x10\xF8\x1A\xFE\x20\x28\x06\xFE\xA4\x28\x02\x18\x12',
                     re.S)
NV_OK = 0x82
NV_RIGHT = re.compile(rb'\x21(..)\x11..\x01\x03\x00\xED\xB0\xFB\xC9\xC3', re.S)

# Part-two access code (Army Moves, compiled code): CALL input number / LD (n),HL / LD HL,(n) / EX DE,HL /
# LD HL,(code) / XOR A / SBC HL,DE / JP Z,right (the next instruction but one) / JP wrong
AC_CHECK = re.compile(rb'\xCD..\x22(..)\x2A(..)\xEB\x2A(..)\xAF\xED\x52\xCA(..)\xC3..', re.S)

MENU = 'Skip manual check'  # the option's name (at most 25 characters)
WHAT = ('no question from the printed material: the check the game asks before going on (Level 9: the troll at '
        'RESTORE; Jet Set Willy: the colour-code card; Digital Integration: the security code) always passes')


def level9_troll(banks):
    """Sites of the Level 9 question routine in a snapshot's banks {n: 16K}: [(bank, offset, original, new)]."""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in L9_ENTRY.finditer(b):
            q2, q = m.group(1), m.group(2)
            t = L9_TAIL.search(b, m.end(), m.start() + L9_REACH)
            if not t or t.group(1) != q or t.group(2) != q2:
                continue                            # not the routine's own success tail: left alone
            e, ok = m.start(), t.end() - 4          # ok: 'vV = #1'
            out.append((bank, e, bytes(b[e:e + 2]), bytes([0x20, ok - (e + 1)])))
    return out


def jsw_grid(banks):
    """Sites of the Jet Set Willy colour-code question, three for each: the first CALL -> JP start (a fresh start);
    and, for a snapshot taken while the card question waits, the key routine's entry -> POP HL / XOR A / RET (Z back
    to the JP Z,start of whichever try called the code routine, as the ENTER path's POP HL / CP / RET does) and its
    wait loop's JP NZ,wait -> JP NZ,entry. Whole instructions for whole instructions, so a PC in the loop stays on
    an instruction. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in JSW_ASK.finditer(b):
            k = JSW_KEYS.search(b, m.end(), m.end() + JSW_REACH)
            w = k and JSW_WAIT.search(b, k.end(), k.end() + 0x30)
            if not w:
                continue                            # no code routine of its own after it: left alone
            key = k.group(1)[0] | k.group(1)[1] << 8
            if (key - w.start()) & 0x3FFF:
                continue                            # CALL key is not this routine
            wait = key + JSW_WAIT_LOOP
            back = b.find(b'\xC2' + bytes([wait & 0xFF, wait >> 8]), w.end(), w.end() + 0x80)
            if back < 0:
                continue
            at = m.start() + 4                      # the first CALL
            out.append((bank, at, bytes(b[at:at + 3]), b'\xC3' + m.group(1)))
            out.append((bank, w.start(), bytes(b[w.start():w.start() + 3]), b'\xE1\xAF\xC9'))
            out.append((bank, back, bytes(b[back:back + 3]), b'\xC2' + k.group(1)))
    return out


def di_security(banks):
    """Sites of the Digital Integration security-code loop: [(bank, offset, original CALL, JP success)]."""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in DI_ENTRY.finditer(b):
            e = m.start()
            t = DI_TAIL.search(b, m.end(), e + DI_REACH)
            if not t:
                continue
            base = (t.group(1)[0] | t.group(1)[1] << 8) - (e + 2)   # the address this bank's offset 0 runs at
            if base & 0x3FFF:
                continue                            # the retry is not this entry: not the routine
            ok = base + t.end() - 1                 # the success tail's CALL
            at = e + DI_LOOP
            out.append((bank, at, bytes(b[at:at + 3]), bytes([0xC3, ok & 0xFF, ok >> 8])))
    return out


def di_softlock(banks):
    """Sites of DI's older security-code key loop: [(bank, offset, original CALL, JR success / NOP)]."""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in SL_KEYS.finditer(b):
            chk = m.start() + 17 + m.group(1)[0]            # the JR Z (ENTER) target
            c = SL_CHECK.match(b, chk)
            if not c or c.end() - 6 + b[c.end() - 7] - 256 > m.start():
                continue                                    # not its own check, or the DJNZ not back to the question
            at = m.start() + SL_LOOP
            rel = c.end() - (at + 2)                        # to the success path, after JP 11CB
            if rel > 0x7F:
                continue
            out.append((bank, at, bytes(b[at:at + 3]), bytes([0x18, rel, 0x00])))
    return out


def padlock_ppw(banks):
    """Sites of the page / paragraph / word question, two for each: the key loop's CALL -> XOR A / RET / NOP, and
    the key routine's wait JR Z,-7 -> NOP / NOP. The routine is a subroutine whose right answer leaves by RET Z
    (A = 0, Z set, carry clear), with nothing of its own on the stack at the key loop; XOR A / RET there leaves the
    same way. A snapshot taken while the key routine waits returns from it at once, and every path from there
    comes back to the key loop. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in PW_KEYS.finditer(b):
            if m.group(1)[0] > 0x7F or not PW_CHECK.match(b, m.start() + 13 + m.group(1)[0]):
                continue                                    # not its own check: left alone
            w = PW_WAIT.search(b, m.end(), m.start() + PW_REACH)
            key = b[m.start() + 1] | b[m.start() + 2] << 8
            if not w or (key - w.start()) & 0x3FFF:
                continue                                    # CALL key is not this routine
            at = m.start()
            out.append((bank, at, bytes(b[at:at + 3]), b'\xAF\xC9\x00'))
            out.append((bank, w.start() + 5, bytes(b[w.start() + 5:w.start() + 7]), b'\x00\x00'))
    return out


def lenslok_input(banks):
    """Sites of the Lenslok, two for each: its caller's CALL -> LD C,3 / NOP (the right-code result, so the game
    starts without the Lenslok), and the code entry's key loop CALL key -> XOR A / RET / NOP (the entry routine
    returns NC for a right code, AND A / RET; nothing of its own is on the stack in the loop), for a snapshot taken
    inside the Lenslok. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in LK_LOOP.finditer(b):
            calls = [c for c in LK_CALL.finditer(b, max(0, m.start() - LK_REACH), m.start())
                     if not ((b[c.start() + 1] | b[c.start() + 2] << 8) - (c.start() + 10)) & 0x3FFF]
            if len(calls) != 1:
                continue                                    # no caller of its own (or more than one): left alone
            c = calls[0].start()
            out.append((bank, c, bytes(b[c:c + 3]), b'\x0E\x03\x00'))
            at = m.start() + LK_KEY
            out.append((bank, at, bytes(b[at:at + 3]), b'\xAF\xC9\x00'))
    return out


def lenslok_di(banks):
    """Sites of the Digital Integration Lenslok, two for each: the caller's CALL -> JP game (the address the
    Lenslok would write into the caller's own JP, so the game starts without the Lenslok), and the code entry's key loop CALL key ->
    XOR A / RET / NOP (Z, the entry's right-code result; its loop counter is popped there), for a snapshot taken
    inside the Lenslok. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in LD_CALLER.finditer(b):
            r = LD_ROUTINE.match(b, int.from_bytes(m.group(1), 'little') & 0x3FFF)
            if not r:
                continue
            e = int.from_bytes(r.group(1), 'little') & 0x3FFF
            if not LD_LOOP.match(b, e + 0x22):
                continue
            j = m.start() + LD_JP
            if b[j - 3] != 0xC4 or b[j] != 0xC3:
                continue
            sets = [x for x in LD_SET.finditer(b) if not (int.from_bytes(x.group(1), 'little') + 3 - (j + 1)) & 0x3FFF]
            if len(sets) != 1:
                continue
            at = m.start() + 4
            out.append((bank, at, bytes(b[at:at + 3]), b'\xC3' + sets[0].group(2)))
            k = e + LD_KEY
            out.append((bank, k, bytes(b[k:k + 3]), b'\xAF\xC9\x00'))
    return out


def lenslok_fb(banks):
    """Sites of the Firebird Lenslok, two for each: the one CALL of the routine -> three NOPs (the routine is a
    subroutine that returns by its RET for a right code, with nothing else kept), so the game starts without the
    Lenslok; and the code entry's key loop CALL key -> XOR A / RET / NOP (NC, the entry's right-code result, as its
    AND A / RET; nothing of its own on the stack in the loop), for a snapshot taken inside the Lenslok.
    [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in FB_ROUTINE.finditer(b):
            r = m.start()
            if b[r + FB_RET] != 0xC9 or b[r + FB_RET - 1] != 0xC7:
                continue                                    # not its own RET / RST 0 ending: left alone
            loops = list(FB_LOOP.finditer(b, m.end(), r + FB_REACH))
            if len(loops) != 1:
                continue
            calls = [c.start() for c in re.finditer(rb'\xCD', b)
                     if c.start() + 3 <= len(b) and not ((b[c.start() + 1] | b[c.start() + 2] << 8) - r) & 0x3FFF]
            if len(calls) != 1:
                continue                                    # no single caller of its own: left alone
            c = calls[0]
            out.append((bank, c, bytes(b[c:c + 3]), b'\x00\x00\x00'))
            at = loops[0].start() + FB_KEY
            out.append((bank, at, bytes(b[at:at + 3]), b'\xAF\xC9\x00'))
    return out


def iff_code(banks):
    """Sites of the IFF-code question, two for each: the typed-word loop's first CALL key -> JR to the instruction
    after the second CALL key (whole instructions: JR +7 / NOP), and that instruction on -> POP BC (the loop's
    counter) / POP IX (the table entry the compare would pop) / JP right-code path (POP BC / wait for ENTER up /
    RET, as a right answer). A snapshot taken in the key routine returns there too. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in IF_LOOP.finditer(b):
            l = m.start()
            base = int.from_bytes(m.group(1), 'little') - (l + IF_DONE)    # the address this bank's offset 0 runs at
            if base & 0x3FFF or b[l + IF_DONE] != 0xC1:
                continue                                    # JP Z,done is not this routine's POP BC: left alone
            p = IF_POPIX.search(b, l + IF_DONE, l + IF_REACH)
            c = p and IF_CMP.search(b, p.end(), p.end() + IF_REACH)
            if not c:
                continue
            ok = (base + c.start() + IF_OK) & 0xFFFF
            out.append((bank, l + 7, bytes(b[l + 7:l + 10]), b'\x18\x07\x00'))
            out.append((bank, l + 16, bytes(b[l + 16:l + 22]), bytes([0xC1, 0xDD, 0xE1, 0xC3, ok & 0xFF, ok >> 8])))
    return out


def novella_word(banks):
    """Sites of the novella-word question, two for each: the typed-word loop's CALL key -> JP right path, and the
    CP 0D / JR Z after it -> JP right path / NOP (for a snapshot taken in the key routine, which comes back there).
    The right path writes the game's interrupt JP and returns, with the loop's stack as it is at the CALL.
    [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in NV_LOOP.finditer(b):
            l = m.start()
            if not NV_CMPS.match(b, l + NV_CMP):
                continue
            r = NV_RIGHT.match(b, l + NV_OK)
            if not r:
                continue
            base = int.from_bytes(r.group(1), 'little') - (l + NV_OK + 13)    # its own JP, after the RET
            if base & 0x3FFF:
                continue
            ok = (base + l + NV_OK) & 0xFFFF
            jp = bytes([0xC3, ok & 0xFF, ok >> 8])
            out.append((bank, l, bytes(b[l:l + 3]), jp))
            out.append((bank, l + 3, bytes(b[l + 3:l + 7]), jp + b'\x00'))
    return out


def access_code(banks):
    """Sites of the part-two access code: the CALL input number -> LD HL,(code), so the number compared is the code
    itself and the JP Z goes the right way with nothing typed. [(bank, offset, original, new)]"""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in AC_CHECK.finditer(b):
            if m.group(1) != m.group(2):
                continue                                    # not the number just stored: left alone
            l = m.start()
            if (int.from_bytes(m.group(4), 'little') - (l + 0x16)) & 0x3FFF:
                continue                                    # JP Z not to the instruction after the JP: left alone
            out.append((bank, l, bytes(b[l:l + 3]), b'\x2A' + m.group(3)))
    return out


KINDS = (('level9_troll', level9_troll), ('jsw_grid', jsw_grid), ('di_security', di_security),
         ('di_softlock', di_softlock), ('padlock_ppw', padlock_ppw), ('lenslok_input', lenslok_input),
         ('lenslok_di', lenslok_di), ('lenslok_fb', lenslok_fb), ('iff_code', iff_code),
         ('novella_word', novella_word), ('access_code', access_code))


def find(snap):
    """Every manual check this module can skip in the snapshot: [(kind, bank, offset, original, new)]."""
    return [(name,) + s for name, f in KINDS for s in f(snap.banks)]


def apply(snap):
    """Write each skip into the snapshot's banks (the copy the build is made from) -> the sites written."""
    done = find(snap)
    for _, bank, off, orig, new in done:
        b = bytearray(snap.banks[bank])
        assert bytes(b[off:off + len(orig)]) == orig
        b[off:off + len(new)] = new
        snap.banks[bank] = bytes(b)
    return done


# ------------------------------------------------------------------------------------------------- byte-level check
class _Snap:
    def __init__(self, banks):
        self.banks = banks


def _bank(parts):
    """A 16K bank of 0xFF filler with byte strings at offsets {offset: bytes}."""
    b = bytearray(b'\xFF' * 0x4000)
    for off, data in parts.items():
        b[off:off + len(data)] = data
    return bytes(b)


def _h(s):
    return bytes.fromhex(s.replace(' ', ''))


def samples():
    """Synthetic routines of each kind, written here from the shapes above (no game bytes): {kind: (banks, sites)},
    sites as find gives them without the kind."""
    l9 = {0x100: _h('79 40 00 05 21 30 09 41 40 48 00 42 05 68 10 05 6F 10'),
          0x130: _h('05 6E 10 21 10 09 41 40 48 01 43 02')}
    jsw = {0x6AC: _h('DD21 8B85 CDC386 CACA87 DD21 AB85 CDC386 CACA87 C30000'),
           0x727: _h('DD21 5059 CD3C87 DD23 DD23 DD23 DD7D FE5C 20F1 18EB'),
           0x73C: _h('01FEF7 ED78 E60F FE0F 20F5 06BF ED78 CB47 2036'),
           0x7B0: _h('FE07 C24787')}
    di = {0x284C: _h('0E03 219DE9 0603 3620 2B 10FB 23 0603 E5 217EE9 CD9DEA E1 CD10EA 30FB'),
          0x292C: _h('2804 DA4EE8 E9 CD56E9')}
    sl = {0x1E79: _h('0E03 210000 CD3BF3 30FB CD91F1 FE80 2824 0C 0D 28F0 FE30 38EC FE3A 30E8'),
          0x1EAE: _h('DD218A61 CD3DF4 A7 ED52 2808 10A8 11FFFF C3CB11 CD9761')}
    pw = {0xA8: _h('CD55C1 FE02 38F9 281B FE04 3832 2017'),
          0xE7: _h('2A76C1 3A62C1 A7 280C 47 1165C1 CD0FC1 3003 AF BE C8 210EC1 35 C232C0 210040 110140 010000 EDB0'),
          0x155: _h('2150B9 CB46 28F9 3A55B9 CB86 C9')}
    lk = {0x3093: _h('76 ED4BF372 0B ED43F372 78 B1 2005 CD586B 1828 CDEE70 28E8 CBAE 3A085C FE20 28DF F5 3E8F D7 F1'
                     '2AEB72 77 23 22EB72 3AD672 3C 32D672 FE02 2804 18C5 37 C9 0614 CD1A6F 210173 110973 0602 1A 13'
                     'BE 2805 C620 BE 2005 23 10F3 A7 C9 37 C9'),
          0x29EE: _h('CDF869 79 FE03 CA3075 C7')}
    ld = {0x2271: _h('CDE5E7 AF ED79 DD215BE9 CDB6E2 3A8BE9 1F 302C F5'),
          0x22B6: _h('CD39E7 CDCAE3 0603 C5 CD53E7 CD29E7 CD5BE6 CDFCE2 CDCAE5 C1'),
          0x22B0: _h('C40FE0 C30080'),
          0x25EC: _h('0E02 C5 01BA41 0B 78 B1 20FB C1 CD00EE 380B 10EF'),
          0x26A4: _h('21B1E2 23 23 23 22B1E6 21C05D 2296E6')}
    fb = {0x213: _h('DD21B6C7 FD213A5C 3E02 CD0116 CD6B0D CD5DC2 CDA8C3 3A81C7 CB1F 382C'),
          0x25B: _h('C7 C9'),
          0x632: _h('76 ED4B8BC7 0B ED438BC7 78 B1 2822 CD88C6 28ED CBAE 3A085C F5 D7 F1 2A86C7 77 23 2286C7 3A79C7'
                    '3C 3279C7 FE02 2804 18D0 37 C9 2199C7 11A1C7 0602 1A 13 BE 2805 C620 BE 2005 23 10F3 A7 C9 37 C9'),
          0x107C: _h('CD13C2')}
    nv = {0x3918: _h('CDF49E FE0D 282C FE5F 281A FE20 38F1 47 3AAAF9 FE14 28E9'),
          0x3981: _h('1104EE 7E 23 47 1A BE 2021 23 13 10F8 1A FE20 2806 FEA4 2802 1812'),
          0x399A: _h('21A7F9 118181 010300 EDB0 FB C9 C3')}
    ac = {0x3E10: _h('CDABBB 22E9FE 2AE9FE EB 2AD7FE AF ED52 CA267E C3497E')}
    iff = {0x10EC: _h('DD216050 0607 C5 CDB77C A7 20FA CDB77C A7 28FA FE0D CA4451 FE08 20'),
           0x1144: _h('C1'),
           0x1162: _h('DDE1 2A6050 ED4B6250 ED5B6450 AF'),
           0x11A1: _h('DD7E02 BD 201D DD7E03 BC 2017 DD7E04 B9 2011 DD7E05 B8 200B C1 01FEBF ED78 CB47 28F7 C9'
                      'C1 05 C27940 C37440')}
    return {'level9_troll': ({3: _bank(l9)}, [(3, 0x100, _h('7940'), _h('2037'))]),
            'jsw_grid': ({2: _bank(jsw)}, [(2, 0x6B0, _h('CDC386'), _h('C3CA87')),
                                            (2, 0x73C, _h('01FEF7'), _h('E1AFC9')),
                                            (2, 0x7B2, _h('C24787'), _h('C23C87'))]),
            'di_security': ({0: _bank(di)}, [(0, 0x2863, _h('CD10EA'), _h('C332E9'))]),
            'di_softlock': ({5: _bank(sl)}, [(5, 0x1E7E, _h('CD3BF3'), _h('184200'))]),
            'padlock_ppw': ({7: _bank(pw)}, [(7, 0xA8, _h('CD55C1'), _h('AFC900')),
                                              (7, 0x15A, _h('28F9'), _h('0000'))]),
            'lenslok_input': ({5: _bank(lk)}, [(5, 0x29EE, _h('CDF869'), _h('0E0300')),
                                                (5, 0x30A6, _h('CDEE70'), _h('AFC900'))]),
            'lenslok_di': ({0: _bank(ld)}, [(0, 0x227B, _h('CDB6E2'), _h('C3C05D')),
                                            (0, 0x25F8, _h('CD00EE'), _h('AFC900'))]),
            'lenslok_fb': ({0: _bank(fb)}, [(0, 0x107C, _h('CD13C2'), _h('000000')),
                                            (0, 0x640, _h('CD88C6'), _h('AFC900'))]),
            'iff_code': ({5: _bank(iff)}, [(5, 0x10F3, _h('CDB77C'), _h('180700')),
                                           (5, 0x10FC, _h('A728FAFE0DCA'), _h('C1DDE1C3B951'))]),
            'novella_word': ({0: _bank(nv)}, [(0, 0x3918, _h('CDF49E'), _h('C39AF9')),
                                              (0, 0x391B, _h('FE0D282C'), _h('C39AF900'))]),
            'access_code': ({5: _bank(ac)}, [(5, 0x3E10, _h('CDABBB'), _h('2AD7FE'))])}


def selfcheck():
    """Each kind found at its own sites in its synthetic routine and written by apply; nothing found in a bank of
    another kind, in plain filler, or when one byte of the shape is changed (the routine broken) -> [problems]."""
    probs = []
    s = samples()
    for kind, (banks, sites) in s.items():
        got = find(_Snap(dict(banks)))
        if got != [(kind,) + x for x in sites]:
            probs.append(('manualskip: sites', kind, got))
            continue
        snap = _Snap(dict(banks))
        apply(snap)
        for bank, off, orig, new in sites:
            if snap.banks[bank][off:off + len(new)] != new:
                probs.append(('manualskip: not written', kind, off))
        for other, (ob, _) in s.items():
            if other != kind and [x for x in find(_Snap(dict(ob))) if x[0] == kind]:
                probs.append(('manualskip: found in another kind', kind, other))
        bank, off = sites[0][0], sites[0][1]
        broken = bytearray(banks[bank])
        broken[off] ^= 0x01                         # the first changed byte no longer the instruction it was
        if [x for x in find(_Snap({bank: bytes(broken)})) if x[0] == kind]:
            probs.append(('manualskip: found in a broken routine', kind))
    if find(_Snap({0: _bank({}), 2: _bank({}), 5: bytes(0x4000)})):
        probs.append(('manualskip: found in filler',))
    snap = _Snap({0: _bank({})})
    if apply(snap) or snap.banks[0] != _bank({}):
        probs.append(('manualskip: apply changed a bank with no check',))
    return probs
