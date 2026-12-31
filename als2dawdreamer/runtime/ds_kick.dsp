import("stdfaust.lib");
ds = library("drum_synth.lib");

// The factory rack sweeps down from about 210 Hz to 43.3 Hz in 150 ms.
process(v) = out,out with {
    hit = ds.strike(v,p.active,p.duration);
    t = hit.age;
    hz = 30 + 170*pow((p.pitch-30)/170, 10.0/3);
    sweep = 360*pow(p.envelope*.01, .8)*exp(-40*t);
    phase = ds.phase(hz+sweep, hit.reset & (p.phaseReset > .5));
    sine = sin(2*ma.PI*phase);
    body = sine + .005*p.overtone*sin(2*ma.PI*phase*3);
    drive = .07*p.overdrive;
    driven = (1+drive)*body/(1+drive*abs(body));
    click = p.click*.65*exp(-850*t)*ds.white(p.stream);
    u = min(1, t/hit.length);
    amp = exp(-2*u)*(1-u^3)^2;
    smooth = ds.attack(t, .00008+.00035*p.attack);
    out = hit.velocity*ds.level(p.volume,6,.33)*amp*(smooth*driven+click);
};
