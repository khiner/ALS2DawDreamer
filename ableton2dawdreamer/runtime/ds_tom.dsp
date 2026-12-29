import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = 40*pow(12.8,p.pitch*.01);
    swept = hz*(1+.022*p.pitchBend*exp(-60*t));
    phase = ds.phase(swept,hit.reset);
    shell = .70*sin(2*ma.PI*phase) + .13*(1-4*abs(ma.frac(phase+.25)-.5));
    tap = (v>0) + .5*ds.white(p.stream)*exp(-500*t);
    color = .01*p.color;
    head = tap : fi.svf.lp(ds.cutoff(700*pow(16,color)),.8);
    // Drive the resonators with the impulse alone. Normalize the impulse
    // response for the pole frequency so tuning does not change strike gain.
    mode(ratio) = ((v>0) : fi.svf.bp(fc,12)) * ma.SR/(2*ma.PI*fc)
        with { fc = ds.cutoff(hz*ratio); };
    membrane = .003*p.tone*(mode(1.59)+.65*mode(2.14)+.38*mode(2.65));
    transient = (.45+color)*head*ds.decay(t,.04) + membrane*ds.decay(t,.5*hit.length);
    out = hit.velocity*ds.level(p.volume,6,.4)*(shell*ds.decay(t,hit.length)+transient);
};
