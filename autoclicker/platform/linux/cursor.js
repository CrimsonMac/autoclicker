// Loaded by Autoclicker while it needs the cursor position (recording).
const SERVICE = "io.github.crimsonmac.Autoclicker";
const PATH = "/cursor";
const IFACE = "io.github.crimsonmac.Autoclicker.Cursor";

function sendPos() {
    const p = workspace.cursorPos;
    callDBus(SERVICE, PATH, IFACE, "pos", Math.round(p.x), Math.round(p.y));
}

function sendGeometry() {
    const g = workspace.virtualScreenGeometry;
    callDBus(SERVICE, PATH, IFACE, "geometry", Math.round(g.x), Math.round(g.y),
             Math.round(g.width), Math.round(g.height));
}

workspace.cursorPosChanged.connect(sendPos);
workspace.virtualScreenGeometryChanged.connect(sendGeometry);
sendGeometry();
sendPos();
