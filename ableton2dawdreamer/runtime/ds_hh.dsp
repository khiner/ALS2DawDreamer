import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    white = ds.white(p.stream);
    pink = (white : fi.lowpass(1,ds.cutoff(250)))*3
         + (white : fi.lowpass(1,ds.cutoff(1500)))*1.5 + white*.55;
    noise = select2(p.noiseColor > .5,white,pink);
    hz = 2300 + 56*p.pitch;
    metal = sum(i,4,ds.sine(hz*ba.take(i+1,(1,1.1,1.431,1.719)),hit.reset))*.11;
    fc = ds.cutoff(1500*pow(5,.01*p.tone));
    high = noise : fi.svf.hp(fc,.71);
    resonant = metal : fi.svf.hp(fc,1.7);
    pitched = select2(p.filterSlope > .5,resonant,resonant : fi.svf.hp(fc,.8));
    attack = ds.attack(t,.00008+.0004*p.attack);
    out = hit.velocity * ds.level(p.volume,18,.8) * ds.decay(t,hit.length)
        * (high*.54 + attack*pitched);
};
