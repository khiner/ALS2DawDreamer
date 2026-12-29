import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = 440*pow(2,(p.pitch-69)/12);
    index = .095*p.amount*ds.decay(t,hit.length);
    blend = p.modulation*.01;
    // Keep the two modulation colors distinct even at the top of the pitch dial.
    modulator = (1-blend)*ds.sine(hz,hit.reset) + blend*ds.sine(2.414*hz,hit.reset);
    angle = 2*ma.PI*ds.phase(hz,hit.reset) + index*modulator;
    feedback = .0004*p.feedback*p.feedback;
    advance(last) = sin(angle + feedback*last*(1-hit.reset));
    carrier = advance ~ _;
    tone = carrier : fi.svf.lp(ds.cutoff(180*pow(96,p.tone*.01)),.71);
    out = hit.velocity*ds.level(p.volume,6,.8)*ds.decay(t,hit.length)*tone;
};
