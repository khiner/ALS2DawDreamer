import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    // The kit's Tune 51.2 hit has a short downward chirp into a 162 Hz body.
    hz = 65+1.89*p.tune;
    phase = ds.phase(hz*(1+1.8*exp(-490*t)),hit.reset);
    shell = sin(2*ma.PI*phase) + .003*p.color*sin(4*ma.PI*phase);
    body = shell : fi.svf.lp(ds.cutoff(hz*(1.2+.065*p.color)),.8);
    noise = ds.white(p.stream);
    fc = ds.cutoff(850+32*p.tune);
    wire = ba.selectn(3,int(p.filterType),noise : fi.svf.lp(fc,.9),
                                          noise : fi.svf.hp(fc,.8),
                                          noise : fi.svf.bp(fc,1.3));
    mix = body*.62*ds.decay(t,.68*hit.length) + .014*p.tone*wire*ds.decay(t,hit.length);
    out = hit.velocity*ds.level(p.volume,12,.8)*mix;
};
