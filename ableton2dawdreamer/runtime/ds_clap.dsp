import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = channel(-1),channel(1) with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = ds.cutoff(650+2500*(p.tune*.01)^2);
    raw = ds.white(p.stream);
    snap = raw + .8*(t==0);
    bright = (snap : fi.svf.bp(hz,1.25)) + .005*p.tone*(raw : fi.svf.hp(ds.cutoff(hz*1.25),.8));
    burst = hit.velocity*bright*ds.decay(t,.024);
    tail = .007*p.tail*hit.velocity*(raw : fi.svf.bp(hz,.85))*ds.decay(t,hit.length);
    // Both sides share the original impulse. Sloppy offsets successive taps,
    // while Spread changes their stereo balance independently.
    hand(side) = burst : taps with {
        spacing = .009+.000035*p.sloppy*(1+side);
        echo(mult) = de.fdelay(16384,ma.SR*spacing*mult);
        taps(x) = .75*x + echo(1,x) + .8*echo(1.91,x) + .6*echo(3.15,x);
    };
    mid = .5*(hand(1)+hand(-1));
    side = .005*p.spread*(hand(1)-hand(-1));
    channel(sign) = p.active*ds.level(p.volume,18,1)*(mid+sign*side+tail);
};
