; Chase H.Q. painted: the work page's numbers and lists, at slot 0 while the drawing code runs (nothing here is code)
        MACRO B_ name_
name_   EQU w_at
w_at    = w_at + 1
        ENDM
        MACRO W_ name_
name_   EQU w_at
w_at    = w_at + 2
        ENDM
        MACRO S_ name_, size_
name_   EQU w_at
w_at    = w_at + size_
        ENDM
; the menu's lines, in the order of cfg_painted and so on; START leaves them alone
g_paint EQU 0x0008                              ; not-address
g_moves EQU 0x0009                              ; not-address
g_music EQU 0x000A                              ; not-address
g_fast  EQU 0x000B                              ; not-address
g_say   EQU 0x000C                              ; not-address
p_tune  EQU 0x000D                              ; not-address: the tunes' first page
g_enter EQU 0x000E                              ; not-address: ENTER while the pack was read
w_at    = 0x0010                                ; not-address: slot 0's first bytes stay free
w_at0   EQU w_at
; ---- two states of the game. Positions are 8.8 segments; the lists begin with S0's segment
        W_ s0_p
        W_ s0_x
        W_ s0_skyh
        W_ s0_turn
        S_ s0_cars, 6 * 4                       ; position, place across, thing (+128 mirrored; 0: none)
        B_ s0_up                                ; how high the player's car is
        B_ s0_look                              ; its picture, +128 mirrored
S_LEN   EQU w_at - s0_p
        W_ s1_p
        W_ s1_x
        W_ s1_skyh
        W_ s1_turn
        S_ s1_cars, 6 * 4
        B_ s1_up
        B_ s1_look
        S_ s0_hop, 6                            ; how high a hit car is off the road
        S_ s1_hop, 6
        S_ s1_place, 6                          ; where the cars are across, between the states
        S_ v_hop, 6                             ; and how high
        B_ v_up                                 ; the player's car
        B_ d_same                               ; this car was there in the state before
; ---- the view being built
        B_ v_f                                  ; the time between the states, 256ths
        B_ v_full                               ; 1: S1 itself
        W_ v_p
        W_ v_xf                                 ; the road's right edge at the view's foot, 16ths of a dot
        W_ v_skyh
        W_ v_turn
        W_ v_scroll
        B_ v_frac                               ; the part of a segment gone by, in 64 steps of 4
        B_ v_ring                               ; the first row's place in the lists
        B_ v_pack                               ; which of the four packets
        B_ v_sky                                ; the stage's first page of sky
        B_ v_stage                              ; 0 to 4
        W_ sky_lo                               ; the first column of the sky in Layer 2
; ---- the road
        W_ r_sp
        W_ r_end
        W_ r_low
        W_ r_save
        W_ r_xl
        W_ r_xr
        W_ r_xl1
        W_ r_xr1
        B_ r_n
        B_ r_i
        B_ r_prev
        B_ r_msb
        B_ r_band
        B_ r_flags
        B_ r_pic                                ; the picture that the lines below have
        W_ r_k                                    ; how a slot goes from line to line: 2^24 / its rows, or of its only line the place, 0.16
        B_ r_nn
        W_ r_d0                                 ; its near end behind the first line
        B_ r_sh
        W_ r_w0
        W_ r_w1
; ---- things
        W_ d_attr                               ; the next sprite's five bytes
        W_ d_load                               ; the next pattern's four
        B_ d_left                               ; sprites left
        B_ d_loads                              ; patterns to load
        B_ d_clips                              ; cut patterns used
        B_ d_stamp                              ; the view's number, for the patterns in use
        B_ d_safe                               ; a pattern that no view used since so many is in none that is still to be seen
        B_ d_next                               ; the pattern that was given away last
        B_ d_now
        B_ d_soon
        B_ d_type
        B_ d_feet
        B_ d_crest
        B_ d_pal
        B_ d_part                               ; rows of a tile that a hill leaves, 0: all
        B_ d_w
        B_ d_cols
        B_ d_rows
        B_ d_y
        B_ d_i
        B_ d_right
        W_ d_x
        W_ d_xr
        W_ d_list
        W_ d_cars
        S_ d_none, 6 * 4 + 2
        W_ z_n                                  ; how far away a thing is: 48 * the row on flat ground it stands on, from the horizon,
        W_ z_y                                  ; the row it does stand on, 8.8,
        W_ z_x                                  ; the road's right edge there and where that would go, 16ths of a dot
        B_ z_b                                  ; the row its size is for
        W_ z_own                                ; the list of these, and before it how wide the thing is: 256ths of Z_N, 16ths of a dot
        W_ d_road                               ; F_R or F_OR
        W_ d_drops                              ; sprites there was no room for, counted for the checks
        W_ d_worst                              ; the most sprites of a view
        B_ d_full
        B_ d_index                              ; which of its sizes the last thing had
        W_ d_gate                               ; a gantry's right leg: its left end, and its row
        B_ d_gaterow
        W_ d_beam
; ---- the clock: lines of the original's picture, 228 T states each
        W_ g_sp
        B_ g_a
        B_ g_speed                              ; for the part that follows
        B_ g_door
        B_ g_waits                              ; how much reads wait at 28 MHz, 0 to 18
        B_ g_prev                               ; the door before
        W_ t_now
        W_ t_mark                               ; when the game's part began
        S_ t_due, 3                             ; the original's own time, 16ths of a line
        W_ t_when0                              ; the state before, its own time
        W_ t_when                               ; the state's own time in lines
        W_ t_b0                                 ; Enhanced movement: when the picture is at the first state, and when at the second
        W_ t_b1
        W_ t_len                                ; how long an update takes, evened out
        B_ f_part                               ; the next view's time, that of a line 192: 256ths and lines
        W_ f_time
        B_ f_ppart                              ; from one frame to the next, the same
        W_ f_period
        W_ f_show                               ; lines behind line 192: from then on a view has to wait
        W_ f_lines                              ; the lines of a frame
; ---- what goes on
        B_ s_reset                              ; the loop begins anew: no state before this one
        B_ s_want                               ; views of the state still to be built
        B_ s_on                                 ; the painted picture is on
        B_ s_stage                              ; the stage whose colours and sky are there
        B_ s_turn                               ; how the game's sky stood
        B_ s_angle                              ; the car's: 4 straight on, 0 all the way; + 128 to the other side
        B_ q_head
        B_ q_count
        W_ s_stone                              ; the game's pictures of the two kinds of stones
        W_ s_speck
        B_ s1_turbo
        B_ s_wheel
        B_ s_face                               ; the portrait on the panel, 0 to 3; 0xFF: what the game shows there itself
        W_ s_lights                             ; the two roof lights as they were drawn last
        B_ z_at                                 ; the panel's next cell
        B_ z_all                                ; all of them have to be drawn
        W_ c_views                              ; views shown
        W_ c_late                               ; frames without a new view
        W_ c_drop                               ; views that never were seen: the next one was due as well
        W_ c_wait                               ; patterns that had to wait for the blank
        W_ c_updates
        W_ c_behind                             ; the most lines the game was behind the original's time
        ; ---- sounds
        B_ a_count                              ; what the game has sent to its AY, still to be passed on
        B_ a_head
        W_ a_delay                              ; how much later than the original
        B_ n_on                                 ; a noise lies ready
        W_ n_time                               ; when it is to be heard
        W_ n_len
        W_ n_q                                  ; for the noise being made
        W_ n_h
        B_ n_d
        B_ n_e
        B_ n_i
        B_ n_j
        B_ n_k
        ASSERT w_at <= 0x0200
; ---- more of them, above the lists
w_at    = 0x1E00                                ; not-address
        ; forks: two roads, each half as wide, their bends the opposite of each other
        B_ s1_fork                              ; one is on
        B_ s_side                               ; the road taken: 0 left, 1 right
        W_ s_fork                               ; where they part, 8.8 segments
        ; a slot of the road
        B_ r_type
        B_ r_look                               ; 0 light, 1 dark; + 2 in a tunnel, + 4 without lanes, + 6 two lanes
        B_ r_cnt                                ; its lines
        S_ r_cut, 4                             ; what is missing of it, as V_CUT, where its own edges are drawn
        W_ f_a                                  ; two roads: the left one's left edge, the right one's
        W_ f_b
        ; the tunnel's ends
        B_ g_drawn                              ; the other picture shows in this view
        B_ g_mode                               ; 0 outside, 1 inside, 2 through its mouth, 3 out through its end
        B_ g_top                                ; the opening's first line
        B_ g_row0                               ; the first row beyond it, 255: none
        W_ g_x1                                 ; and its first and last dot
        W_ g_x2
        B_ g_end                                ; the first line of the rock
        B_ g_w1                                 ; the Copper's wait for the road, for the rock on the right, between the two where there is no road
        B_ g_w2
        B_ g_wm
        B_ g_sl                                 ; the scrolls of the rock's two sides
        B_ g_sr
        B_ g_row                                ; its row less the line's number
        B_ g_next                               ; from this line up the rows begin again, so many further down
        B_ g_wrap
        B_ g_lim                                ; the first such line
        B_ r_hor                                ; the last line of the road, and one up
        W_ d_lo                                 ; where a tile may stand, 32 more than the screen's
        W_ d_span
        B_ d_fork
        B_ d_ty
        S_ d_order, 7 * 4 + 2                   ; the cars in view and the helicopter, the nearest first: distance, which
        ; ---- effects, in the two states: how much higher the player's car stands, the helicopter, bits that fly: picture or 255, place, row
        B_ s0_low
        B_ s0_heli
        W_ s0_hx
        B_ s0_hh
        S_ s0_bits, 3 * 3
        B_ s1_low
        B_ s1_heli
        W_ s1_hx
        B_ s1_hh
        S_ s1_bits, 3 * 3
FX_LEN  EQU s1_low - s0_low
        B_ f_tick                               ; as the game has them now
        B_ f_rot
        B_ f_light                              ; 1 dark, 2 it shines
        B_ f_arm
        B_ f_burst
        B_ f_smoke
        B_ f_bar
        B_ f_arrow
        B_ f_level                              ; how badly the wanted car is hit
        B_ f_row                                ; how far away it is
        B_ f_target                             ; which car it is
        S_ f_dust, 3
        B_ f_bits
        B_ f_text
        B_ f_fade                               ; 0 to 8: dark
        B_ s_fade
        B_ s_dirty                              ; the palettes have to be loaded
        B_ v_low
        B_ d_air
        B_ t_n                                  ; pairs of letters
        B_ t_font
        B_ t_x
        B_ t_y
        B_ x_b
        B_ x_k
        W_ x_x
        B_ x_feet
        B_ x_crest
        B_ x_w
w_at    = (w_at + 7) & -8
        S_ w_fade, 8
        ASSERT w_fade >> 8 == (w_fade + 7) >> 8
        S_ b_was, 4                             ; four of the Next's registers, as the game had them
        B_ s_page                               ; the page that is there, P_DARK to P_CONG, 0: none
        B_ s_rows                               ; pages have used the road's rows and colours
        B_ v_none                               ; + 1: the player's car is not there; + 2: the turbos are not
        B_ g_iff                                ; what the game's interrupts were
        B_ t_used                               ; patterns made of letters
        B_ t_left
        B_ t_page
        S_ t_open, 3                            ; the original's time when the update began (Enhanced speed)
        W_ m_next                               ; the line of the clock of the tune's next frame
        B_ m_ev                                 ; the tune for what the game is at
        B_ m_want                               ; the one to begin with now
        B_ m_cur                                ; the one that plays
        W_ m_left                               ; its frames that are left: 0: it is over
        B_ m_page                               ; the next one's page,
        W_ m_at                                 ; and its place
        B_ m_hit                                ; the tune is quiet for a noise
        W_ m_until                              ; until then
        ; ---- Arcade speech
        B_ p_noise                              ; where the noises are made
        W_ y_next                               ; the line of the clock when more samples are due
        W_ y_p                                  ; the sample that went out then, its address,
        W_ y_pt                                 ; and that line
        W_ y_sf                                 ; written so far
        W_ y_n
        W_ y_quiet                              ; so many samples until the whole ring is silent
        B_ y_id                                 ; the phrase that is on, + 1, 0: none
        B_ y_q                                  ; the one that follows, + 1
        B_ y_q2                                 ; and one after that
        W_ y_gap                                ; silence between them
        B_ y_page                               ; the next byte's page,
        W_ y_at                                 ; and place at slot 6
        W_ y_left
        W_ y_step                               ; the step * 16; the last sample
        W_ y_nl                                 ; the noise: samples left,
        W_ y_na                                 ; the next one
        W_ y_nf                                 ; and where it goes
        B_ y_off                                ; the DMA waits
        B_ e_mon
        B_ e_burn
        B_ e_hunt
        B_ e_over
        B_ e_late
        B_ e_level
        B_ e_turn
        B_ e_was                                ; G_LATE, an update ago
        ; ---- the tunnel's bends
        B_ g_in                                 ; all of the road in view is inside
        B_ g_shut                               ; nothing is seen above this line
        ASSERT w_at <= 0x1F00
w_text  EQU 0x0200                              ; not-address: pairs of letters: x, row, which. The stack never comes that far down (it needs less than 100 bytes)
NTEXT   EQU 64                                  ; not-address
w_stack EQU 0x0400                              ; not-address: it grows down
w_curve EQU 0x0400                              ; not-address: 48 of each: what the road does at a segment
w_slope EQU 0x0430                              ; not-address
w_type  EQU 0x0460                              ; not-address
w_right EQU 0x0490                              ; not-address
w_left  EQU 0x04C0                              ; not-address
w_obst  EQU 0x0500                              ; not-address: things lying on the road, their place across
w_across EQU 0x0530                             ; not-address
W_LISTS EQU 0x0560 - 0x0400                     ; not-address
w_h     EQU 0x0561                              ; not-address: the row at the view's foot first
w_m     EQU 0x0581                              ; not-address
v_h     EQU w_h + 1                             ; not-address
v_m     EQU w_m + 1                             ; not-address
v_cut   EQU 0x05A0                              ; not-address: 21 x 4
w_r     EQU 0x0600                              ; not-address
w_l     EQU 0x0630                              ; not-address
w_base  EQU 0x0660                              ; not-address: how large things are at each row
w_or    EQU 0x1C00                              ; not-address: the other road of a fork
w_ol    EQU 0x1C30                              ; not-address
v_r     EQU w_r + 2                             ; not-address
v_l     EQU w_l + 2                             ; not-address
; in fractions: rows 8.8, dots in 16ths
f_y     EQU 0x1F00                              ; not-address: where each row stands
f_w     EQU 0x1F2C                              ; not-address: how wide the road is there
f_r     EQU 0x1F58                              ; not-address: its right edge
f_or    EQU 0x1F84                              ; not-address: that of a fork's other road
c_l     EQU 0x1FB0                              ; not-address: what goes from line to line: a place, 256ths of its last bit first, and its step
c_r     EQU 0x1FB6                              ; not-address
c_el    EQU 0x1FBC                              ; not-address
c_er    EQU 0x1FC2                              ; not-address
f_t     EQU 0x1FC8                              ; not-address: where its right edge would go from each row on, at the horizon
f_ot    EQU 0x1C60                              ; not-address: and that of the other road
p_stamp EQU 0x0680                              ; not-address: the 128 patterns: the view that used them last
p_owner EQU 0x0700                              ; not-address: the tiles in them, a word each
; ---- four packets: what a view needs besides its Copper list
K_ATTR  EQU 0                                   ; not-address: 128 sprites
K_LOAD  EQU 640                                 ; not-address: patterns: number, page, address
K_LOADS EQU 640 + 512                           ; not-address: how many
K_LIST  EQU K_LOADS + 1                         ; not-address: the Copper list, its length
K_LEN   EQU K_LOADS + 3                         ; not-address
K_WHEN  EQU K_LOADS + 5                         ; not-address: the line of the clock from which it may be shown
K_SIZE  EQU 0x0500                              ; not-address
packets EQU 0x0800                              ; not-address: to 0x1BFF
NPACK   EQU 4                                   ; not-address
EVERY   EQU 1                                   ; not-address: frames that each view is seen: 1 is 48 a second at the most, 2 is 24
a_ring  EQU 0x1D00                              ; not-address: 16 times: when, the 12 registers
; what a door has saved, on W_STACK
SV_AF   EQU w_stack - 4                         ; not-address
SV_BC   EQU w_stack - 6                         ; not-address
SV_DE   EQU w_stack - 8                         ; not-address
SV_HL   EQU w_stack - 10                        ; not-address
