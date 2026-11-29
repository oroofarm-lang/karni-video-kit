/* Frame Picker — ExtendScript side (Premiere 2023+). Every entry point returns a JSON string. */
/* global app, qe */

/* ExtendScript (ES3) may lack JSON. Minimal stand-in; parse only ever sees our own panel's data. */
if (typeof JSON !== "object") { JSON = {}; }
if (typeof JSON.stringify !== "function") {
    JSON.stringify = function (v) {
        var t = typeof v;
        if (v === null || t === "undefined" || t === "function") { return "null"; }
        if (t === "number") { return isFinite(v) ? String(v) : "null"; }
        if (t === "boolean") { return String(v); }
        if (t === "string") {
            return '"' + v.replace(/[\\"\u0000-\u001f]/g, function (c) {
                var m = { "\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t" };
                return m[c] || "\\u" + ("0000" + c.charCodeAt(0).toString(16)).slice(-4);
            }) + '"';
        }
        var parts = [], i, k;
        if (v instanceof Array) {
            for (i = 0; i < v.length; i++) { parts.push(JSON.stringify(v[i])); }
            return "[" + parts.join(",") + "]";
        }
        for (k in v) {
            if (v.hasOwnProperty(k) && typeof v[k] !== "function" && typeof v[k] !== "undefined") {
                parts.push(JSON.stringify(k) + ":" + JSON.stringify(v[k]));
            }
        }
        return "{" + parts.join(",") + "}";
    };
}
if (typeof JSON.parse !== "function") {
    JSON.parse = function (s) { return eval("(" + s + ")"); };
}


/* The "moments" live on video track 1 of the active sequence. A moment's decision is stored in
   the clip itself, so it survives saving and moving the project between computers:
   name prefix (yes / must / no) + the clip is disabled when rejected. */
var WP = (function () {
    var MARK = { yes: "✓ ", must: "★ ", no: "✗ " };

    function json(v) { return JSON.stringify(v); }
    function fail(msg) { return json({ error: msg }); }

    function stateOf(name) {
        for (var k in MARK) { if (MARK.hasOwnProperty(k) && name.indexOf(MARK[k]) === 0) { return k; } }
        return "";
    }
    function bare(name) { var s = stateOf(name); return s ? name.substring(MARK[s].length) : name; }

    function seqOrNull() { return app.project.activeSequence; }

    /* Index of the clip that covers time t (seconds) on a track; -1 if none. Clips are in time order. */
    function indexAt(clips, t) {
        var lo = 0, hi = clips.numItems - 1;
        while (lo <= hi) {
            var mid = (lo + hi) >> 1, c = clips[mid];
            if (t < c.start.seconds - 0.0005) { hi = mid - 1; }
            else if (t >= c.end.seconds - 0.0005) { lo = mid + 1; }
            else { return mid; }
        }
        return -1;
    }
    /* Index of the first clip that starts after t; numItems if none. */
    function firstAfter(clips, t) {
        var lo = 0, hi = clips.numItems;
        while (lo < hi) {
            var mid = (lo + hi) >> 1;
            if (clips[mid].start.seconds > t + 0.0005) { hi = mid; } else { lo = mid + 1; }
        }
        return lo;
    }

    function fileOf(c) {
        var pi = c.projectItem, p = pi && pi.getMediaPath ? pi.getMediaPath() : "";
        return p ? new File(p).name : (pi ? pi.name : "");
    }

    function describe(clips, i) {
        var c = clips[i], n = c.name;
        return { index: i, total: clips.numItems, name: bare(n), state: stateOf(n),
                 start: c.start.seconds, end: c.end.seconds,
                 "in": c.inPoint.seconds, out: c.outPoint.seconds, file: decodeURI(fileOf(c)) };
    }

    function current() {
        var seq = seqOrNull();
        if (!seq) { return fail("אין סיקוונס פתוח"); }
        var clips = seq.videoTracks[0].clips;
        var i = indexAt(clips, seq.getPlayerPosition().seconds);
        if (i < 0) { return json({ sequence: seq.name, total: clips.numItems, none: true }); }
        var d = describe(clips, i); d.sequence = seq.name;
        return json(d);
    }

    function jump(seq, clips, i) {
        if (i < 0 || i >= clips.numItems) { return false; }
        seq.setPlayerPosition(clips[i].start.ticks);
        return true;
    }

    /* dir: +1 next clip, -1 previous clip. */
    function go(arg) {
        var seq = seqOrNull();
        if (!seq) { return fail("no sequence"); }
        var clips = seq.videoTracks[0].clips, t = seq.getPlayerPosition().seconds;
        var i = indexAt(clips, t), target;
        if (arg.dir > 0) { target = firstAfter(clips, t); }
        else { target = i >= 0 ? i - 1 : firstAfter(clips, t) - 1; }
        if (!jump(seq, clips, target)) { return json({ edge: true }); }
        if (arg.play) { play(); }
        return current();
    }

    /* Audio clips that cover the same span as a video clip follow its on/off state. */
    function setPartners(seq, v, off) {
        for (var t = 0; t < seq.audioTracks.numTracks; t++) {
            var clips = seq.audioTracks[t].clips;
            var i = indexAt(clips, v.start.seconds + 0.001);
            if (i >= 0 && Math.abs(clips[i].start.seconds - v.start.seconds) < 0.002 &&
                Math.abs(clips[i].end.seconds - v.end.seconds) < 0.002) { clips[i].disabled = off; }
        }
    }

    /* state: "yes" | "must" | "no" | "" (clear). advance: jump to the next clip afterwards. */
    function mark(arg) {
        var seq = seqOrNull();
        if (!seq) { return fail("no sequence"); }
        var clips = seq.videoTracks[0].clips;
        var i = indexAt(clips, seq.getPlayerPosition().seconds);
        if (i < 0) { return json({ none: true }); }
        var c = clips[i], off = arg.state === "no";
        c.name = (MARK[arg.state] || "") + bare(c.name);
        if (c.disabled !== off) { c.disabled = off; setPartners(seq, c, off); }
        var done = describe(clips, i);
        if (arg.advance && jump(seq, clips, i + 1) && arg.play) { play(); }
        return json({ marked: done });
    }

    function play() {
        try { app.enableQE(); qe.startPlayback(); return json({ ok: true }); }
        catch (e) { return fail(String(e)); }
    }
    function stop() {
        try { app.enableQE(); qe.stopPlayback(); return json({ ok: true }); }
        catch (e) { return fail(String(e)); }
    }

    /* Every moment of the active sequence, as compact rows. */
    function list() {
        var seq = seqOrNull();
        if (!seq) { return fail("no sequence"); }
        var clips = seq.videoTracks[0].clips, rows = [];
        for (var i = 0; i < clips.numItems; i++) {
            var c = clips[i], n = c.name;
            rows.push([stateOf(n), bare(n), decodeURI(fileOf(c)),
                       c.inPoint.seconds, c.outPoint.seconds, c.start.seconds, c.end.seconds]);
        }
        var p = app.project.path, folder = p ? new File(p).parent.fsName : "";
        return json({ sequence: seq.name, project: app.project.name, folder: folder, rows: rows });
    }

    /* Prototype helper: which members a timeline clip really has in this Premiere version. */
    function probe() {
        var seq = seqOrNull();
        if (!seq) { return fail("no sequence"); }
        var c = seq.videoTracks[0].clips[0], names = [], k;
        var r = c.reflect;
        for (k = 0; k < r.methods.length; k++) { names.push(r.methods[k].name + "()"); }
        for (k = 0; k < r.properties.length; k++) { names.push(r.properties[k].name); }
        return json({ version: app.version, members: names });
    }

    /* Move the playhead by d seconds (fast scan while an arrow key is held). */
    function nudge(arg) {
        var seq = seqOrNull();
        if (!seq) { return fail("no sequence"); }
        var t = seq.getPlayerPosition().seconds + arg.d;
        var endT = seq.end ? Number(seq.end) / 254016000000 : 1e9;
        if (t < 0) { t = 0; }
        if (t > endT) { t = endT; }
        seq.setPlayerPosition(String(Math.round(t * 254016000000)));
        return json({ t: t });
    }

    return { nudge: nudge, current: current, go: go, mark: mark, play: play, stop: stop, list: list, probe: probe };
}());
