; Cabal 1.1 Enhanced colours: the same hooks with the painted renderer (games/cabal.md "Version 1.1").
        DEFINE ENHANCED
        INCLUDE "cabal_hooks.asm"
        SAVEBIN "cabal_rom.bin",rom,rom_end-rom
        SAVEBIN "cabal_setup.bin",setup,setup_end-setup
        SAVEBIN "cabal_strip.bin",strip,strip_end-strip
        SAVEBIN "cabal_p28.bin",p28,p28_end-p28
        SAVEBIN "cabal_fig.bin",fig,fig_end-fig
        SAVEBIN "cabal_figx.bin",figx,figx_end-figx
