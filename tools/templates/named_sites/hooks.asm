; TEMPLATE hook source (docs/SITES_PLAYBOOK.md). Not built. Profile hooks section: "sites": "my_game".
; tools/asm2profile.py passes SITE_<NAME> (upper case, dots to underscores) and HW_<NAME> as -D values.
; No game address in this file: take it from SITE_* / HW_*.
        ORG 0x0000              ; not-address: hook code is placed by the profile, 0 is a placeholder

h_plotter:
        ld hl,HW_SCREEN         ; the screen base, from hwaddr
        ; ... the replacement for the plotter body ...
        jp SITE_PLOTTER_WRITE   ; continue in the game where the table says
