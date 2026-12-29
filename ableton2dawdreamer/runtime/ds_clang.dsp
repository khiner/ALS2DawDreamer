import("stdfaust.lib");
ds = library("drum_synth.lib");

process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = 290*pow(5.6,p.pitch*.01);
    osc(ratio) = os.polyblep_square(ds.cutoff(hz*ratio));
    metal = .0035*(p.toneA*osc(1)+p.toneB*osc(1.492));
    texture = metal + .007*p.noise*ds.white(p.stream);
    center = ds.cutoff(750*pow(9,p.filter*.01));
    bell = (texture : fi.svf.hp(center*.43,.8)) + (texture : fi.svf.bp(center,1.6));
    // Keep the last clave audible for its full decay after the repeat train.
    count = ba.sAndH(hit.reset,min(5,floor(.05*p.claveRepeat+.5)));
    elapsed = t - .075*min(count,floor(t/.075));
    clave = .8*sin(2*ma.PI*ds.cutoff(hz*2.95)*elapsed)
          + .15*ds.white(p.stream)*exp(-410*elapsed);
    signal = select2(p.clave > .5,bell*ds.decay(t,hit.length),clave*ds.decay(elapsed,hit.length));
    out = hit.velocity*ds.level(p.volume,6,.8)*signal;
};
