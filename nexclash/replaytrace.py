"""A bounded recording trace: on_pc at chosen addresses of an RZX replay (C simulator).

Shared pool: moved here from the game module that first wrote it, so no game imports another game. Nothing here
knows a game by name.
"""
from . import sk as _sk


def trace(rzx_path,pcs,on_pc,stop=None):
    """Bounded C-simulator recording trace, using the shared probe's hook protocol."""
    import skoolkit.rzxplay as rp
    from skoolkit import SkoolKitError
    from skoolkit.snapshot import Snapshot
    from types import SimpleNamespace
    blocks=rp.parse_rzx(str(rzx_path))
    while blocks and isinstance(blocks[-1].obj,Snapshot):blocks.pop()
    ctx=rp.RZXContext(None)
    ctx.total_frames=sum(len(b.obj.frames) for b in blocks if isinstance(b.obj,rp.InputRecording))
    if stop:ctx.total_frames=min(stop,ctx.total_frames)
    class Sink:
        def write(self,s):pass
    ctx.tracefile=Sink();wanted=frozenset(pcs)
    def visit(tf,c,fc,pc):
        if pc in wanted:on_pc(pc,c.simulator,c.frame_count,fc)
    _hk=_sk.replay_hook(visit).__enter__();error=None
    try:
        opts=SimpleNamespace(cmio=False,python=False,quiet=True,stop=stop or 0,force=False)
        while blocks:
            rp.process_block(blocks.pop(0).obj,opts,0,ctx)
            if ctx.stop:break
    except SkoolKitError as e:error=str(e)
    finally:_hk.__exit__()
    return ctx.frame_count,error
