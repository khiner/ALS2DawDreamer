import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = 245 * pow(7,p.pitch*.01);
    // Inharmonic pulse pairs form the metallic wash. The bell rings longer.
    pulse(ratio) = os.polyblep_square(ds.cutoff(hz*ratio));
    wash = pulse(1)*pulse(1.342) + pulse(1.823)*pulse(2.367) + pulse(2.88)*pulse(3.617);
    bell = ds.sine(hz*4.29,hit.reset) + .55*ds.sine(hz*6.11,hit.reset);
    fc = ds.cutoff(650*pow(14,p.tone*.01));
    bright = (.45*ds.white(p.stream) + .105*wash) : fi.svf.hp(fc,.75);
    body = (.12*bell : fi.svf.hp(fc,1.15)) * ds.decay(t,hit.length);
    out = hit.velocity*ds.level(p.volume,6,.8)*(body+bright*ds.decay(t,.72*hit.length));
};
