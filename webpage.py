PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wi-Fi Device Scanner</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--text:#14181f;--muted:#6b7380;--line:#e4e7ec;--accent:#2563eb;--ok:#16a34a;--warn:#d97706;--bad:#dc2626}
@media (prefers-color-scheme:dark){:root{--bg:#0e1116;--card:#161b22;--text:#e6e9ee;--muted:#8b94a1;--line:#262d37;--accent:#60a5fa;--ok:#4ade80;--warn:#fbbf24;--bad:#f87171}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:24px 16px}
h1{font-size:22px;margin:0 0 4px}
.sub{color:var(--muted);margin-bottom:20px}
.bar{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:16px}
button{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:10px 18px;font-size:15px;cursor:pointer}
button:disabled{opacity:.6;cursor:wait}
button.small{padding:5px 10px;font-size:13px;margin-right:6px}
button.ghost{background:transparent;color:var(--accent);border:1px solid var(--line)}
input[type=search],input[type=text]{padding:9px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--text);font-size:15px}
input[type=search]{flex:1;min-width:180px}
label{color:var(--muted);font-size:14px;display:flex;gap:6px;align-items:center}
.stats{display:flex;gap:12px;margin-bottom:16px;flex-wrap:wrap}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;min-width:140px}
.stat b{display:block;font-size:22px}
.stat span{color:var(--muted);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow-x:auto}
table{width:100%;border-collapse:collapse;min-width:980px}
th,td{text-align:left;padding:10px 14px;border-bottom:1px solid var(--line);white-space:nowrap;vertical-align:middle}
th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:0}
tr.hw td:first-child{box-shadow:inset 3px 0 0 var(--accent)}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13.5px}
.tag{font-size:11px;padding:2px 7px;border-radius:99px;margin-left:6px;border:1px solid currentColor}
.me{color:var(--ok)}.gw{color:var(--warn)}
.empty{padding:30px;text-align:center;color:var(--muted)}
.err{color:var(--bad);margin-bottom:12px}
.name{width:170px;padding:6px 9px;font-size:14px}
.bars{display:inline-flex;gap:2px;align-items:flex-end;margin-right:8px;vertical-align:middle}
.b{width:4px;background:var(--line);border-radius:1px;display:inline-block}
.b.on.l1{background:var(--bad)}.b.on.l2{background:var(--warn)}.b.on.l3,.b.on.l4{background:var(--ok)}
.muted{color:var(--muted);font-size:13px}
#toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#111;color:#fff;padding:9px 16px;border-radius:8px;font-size:14px;opacity:0;transition:opacity .2s;pointer-events:none}
#toast.show{opacity:.92}
.note{color:var(--muted);font-size:13px;margin-top:14px}
</style></head><body><div class="wrap">
<h1>Wi-Fi Device Scanner</h1>
<div class="sub" id="sub">Press Scan to find devices on your network.</div>
<div class="bar">
  <button id="btn" onclick="run()">Scan network</button>
  <input type="search" id="q" placeholder="Filter by name, IP, MAC, vendor…" oninput="render()">
  <label><input type="checkbox" id="hwonly" onchange="render()"> Hardware only</label>
  <label>SSH user <input type="text" id="user" value="pi" size="8" oninput="saveUser()"></label>
  <label><input type="checkbox" id="auto" onchange="toggleAuto()"> Auto-refresh (30s)</label>
</div>
<div id="err" class="err"></div>
<div class="stats">
  <div class="stat"><b id="n">–</b><span>Devices found</span></div>
  <div class="stat"><b id="nh">–</b><span>Hardware boards</span></div>
  <div class="stat"><b id="sn">–</b><span>Subnet</span></div>
  <div class="stat"><b id="wf">–</b><span id="wfl">Your Wi-Fi signal</span></div>
  <div class="stat"><b id="t">–</b><span>Last scan</span></div>
</div>
<div class="card"><table>
<thead><tr><th>IP address</th><th>Name / tag</th><th>MAC</th><th>Hostname</th><th>Vendor / type</th><th>Signal</th><th>HW</th><th>Actions</th></tr></thead>
<tbody id="rows"><tr><td colspan="8" class="empty">No scan yet.</td></tr></tbody>
</table></div>
<div class="note">Signal column: <b>dBm</b> = true RSSI (only when this PC is the hotspot/AP on Linux). Otherwise it shows link quality from ping latency and packet loss. Names and HW flags are saved by MAC address in <span class="mono">device_labels.json</span>.</div>
</div>
<div id="toast"></div>
<script>
let data=[],timer=null;
const $=id=>document.getElementById(id);
$('user').value=localStorage.getItem('sshUser')||'pi';
function saveUser(){localStorage.setItem('sshUser',$('user').value.trim()||'pi')}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),1600)}
function bars(n){let h='';for(let i=1;i<=4;i++)h+=`<i class="b ${i<=n?'on l'+n:''}" style="height:${4+i*3}px"></i>`;return `<span class="bars">${h}</span>`}
function sig(d){
  if(d.is_me)return '<span class="muted">—</span>';
  if(d.sig_src==='rssi')return bars(d.bars)+`<span class="mono" title="True RSSI from the access point">${d.rssi} dBm</span>`;
  if(d.bars===0)return '<span class="muted" title="No ping reply (device may block ping)">no reply</span>';
  return bars(d.bars)+`<span class="muted" title="Link quality estimated from ping">${d.ms} ms · ${d.loss}% loss</span>`;
}
function render(){
  const q=$('q').value.toLowerCase(),hwo=$('hwonly').checked;
  const rows=data.filter(d=>(!hwo||d.is_hw)&&(d.ip+d.mac+d.hostname+d.vendor+d.label).toLowerCase().includes(q));
  $('rows').innerHTML=rows.length?rows.map(d=>`<tr class="${d.is_hw?'hw':''}">
    <td class="mono">${esc(d.ip)}${d.is_me?'<span class="tag me">this device</span>':''}${d.is_gateway?'<span class="tag gw">router?</span>':''}</td>
    <td>${d.mac==='—'?'<span class="muted">—</span>':`<input class="name label" data-mac="${esc(d.mac)}" type="text" maxlength="60" placeholder="Add name…" value="${esc(d.label)}">`}</td>
    <td class="mono">${esc(d.mac)}</td><td>${esc(d.hostname||'—')}</td><td>${esc(d.vendor)}</td>
    <td>${sig(d)}</td>
    <td>${d.mac==='—'?'':`<input type="checkbox" class="hwchk" data-mac="${esc(d.mac)}" ${d.is_hw?'checked':''} title="Mark as hardware board">`}</td>
    <td><button class="small ghost copy" data-t="ssh ${esc($('user').value.trim()||'pi')}@${esc(d.ip)}">Copy SSH</button><button class="small ghost copy" data-t="${esc(d.ip)}">Copy IP</button></td></tr>`).join('')
    :'<tr><td colspan="8" class="empty">No devices to show.</td></tr>';
}
async function post(mac,body){
  try{await fetch('/api/label',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mac,...body})})}
  catch(e){toast('Could not save')}
}
$('rows').addEventListener('change',e=>{
  const el=e.target,d=data.find(x=>x.mac===el.dataset.mac);if(!d)return;
  if(el.classList.contains('label')){d.label=el.value.trim();post(d.mac,{label:d.label});toast('Name saved')}
  if(el.classList.contains('hwchk')){d.is_hw=el.checked;post(d.mac,{hw:el.checked});stats();render()}
});
$('rows').addEventListener('click',e=>{
  const b=e.target.closest('.copy');if(!b)return;
  const text=b.dataset.t;
  const done=()=>toast('Copied: '+text);
  if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(text).then(done,()=>fallback(text,done));
  else fallback(text,done);
});
function fallback(text,cb){const a=document.createElement('textarea');a.value=text;document.body.appendChild(a);a.select();try{document.execCommand('copy');cb()}catch(e){toast('Copy failed')}a.remove()}
function stats(){$('n').textContent=data.length;$('nh').textContent=data.filter(d=>d.is_hw).length}
async function run(){
  const b=$('btn');b.disabled=true;b.textContent='Scanning… (~15–25s)';$('err').textContent='';
  try{
    const r=await fetch('/api/scan');if(!r.ok)throw new Error('Server error '+r.status);
    const j=await r.json();data=j.devices;stats();
    $('sn').textContent=j.subnet;$('t').textContent=new Date().toLocaleTimeString();
    $('sub').textContent='Scanned from '+j.my_ip+(j.wifi.ssid?'  ·  Wi-Fi: '+j.wifi.ssid:'');
    $('wf').textContent=j.wifi.rssi!==null?j.wifi.rssi+' dBm':'n/a';
    render();
  }catch(e){$('err').textContent='Scan failed: '+e.message}
  b.disabled=false;b.textContent='Scan network';
}
function toggleAuto(){clearInterval(timer);if($('auto').checked){run();timer=setInterval(run,30000)}}
$('user').addEventListener('change',render);
</script></body></html>"""
