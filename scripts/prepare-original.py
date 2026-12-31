#!/usr/bin/env python3
"""Stage recovered release assets without modifying the recovery archive."""
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]


def prepare(resources):
    source = ROOT / 'recovered/wuwa-tappo-cn-1.0.7/frontend'
    recovery = json.loads((source.parent / 'manifest.json').read_text())
    archived = {item['path'].lstrip('/'): item['sha256'] for item in recovery['resources']}
    actual = {str(path.relative_to(source)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in source.rglob('*') if path.is_file()}
    if actual != archived:
        raise ValueError('Recovered frontend differs from the original extraction manifest')
    target = resources / 'original'
    shutil.copytree(source, target)
    html = (target / 'index.html').read_text()
    # HTTPS official services are available in normal mode; audit mode stays offline.
    html = html.replace('<meta charset="UTF-8" />', """<meta charset="UTF-8" />
    <meta http-equiv="Content-Security-Policy" content="default-src 'self' wuwa: data: blob:; script-src 'self' wuwa: 'unsafe-inline' 'unsafe-eval' https://*.kurogame.com https://*.kurogames.com https://*.kurogames-global.com; style-src 'self' wuwa: 'unsafe-inline' https://*.kurogame.com https://*.kurogames.com; connect-src 'self' wuwa: https://*.kurogame.com https://*.kurogames.com https://*.kurogames-global.com wss://api-mc-wuwatappo.kurogames-global.com; img-src 'self' wuwa: data: blob: https:; frame-src https://*.kurogame.com https://*.kurogames.com; object-src 'none'; base-uri 'self'">""")
    html = html.replace('<div id="app"></div>', '<div id="app"></div><script src="./offline-assets.js"></script>')
    (target / 'index.html').write_text(html)
    entry = target / 'assets/index-BgjmWemv.js'
    original = entry.read_text()
    staged = original
    patches = []

    # A downloaded CJK font can leave a fresh sfnt buffer in WebKit's GPU
    # process on successive redraws. Keep the release's family aliases so the
    # main window, settings and login views all resolve to the same local faces.
    stylesheet = target / 'assets/index-CbmlPvlT.css'
    css = stylesheet.read_text()
    for filename, face in [('975MaruSC-Medium-CqkJPt5f.woff2', 'PingFangSC-Medium'),
                           ('975MaruSC-Bold-iviPgHHc.woff2', 'PingFangSC-Semibold')]:
        before = f'url(./{filename}) format("woff2")'
        after = f'local("{face}")'
        if css.count(before) != 1:
            raise ValueError(f'Original font source changed: {filename}')
        css = css.replace(before, after)
        patches.append({'file': stylesheet.name, 'reason': 'Resolve Simplified Chinese fonts locally on macOS',
                        'before': before, 'after': after})
    stylesheet.write_text(css)

    def replace(before, after, reason):
        nonlocal staged
        if staged.count(before) != 1:
            raise ValueError(f'Original adapter patch drift: {reason}')
        staged = staged.replace(before, after)
        patches.append({'reason': reason, 'before': before, 'after': after})

    replace('loaderModule.init(kurodataConfig);window.kurodata=loaderModule;initTrackCommonProps();initFrontendAlertReporting();',
            'window.kurodata=macOSTracking;', 'Disable external analytics and diagnostics initialization')
    members = ['track', 'setSuperProperties', 'flush', 'getDeviceId']
    for member in members:
        before = 'loaderModule.' + member
        count = staged.count(before)
        if count == 0:
            raise ValueError(f'Telemetry adapter drift: {member}')
        staged = staged.replace(before, 'macOSTracking.' + member)
        patches.append({'reason': 'Disable outbound telemetry member', 'member': member, 'count': count})
    staged = """const macOSTracking={track(){},setSuperProperties(){},flush(){return Promise.resolve()},getDeviceId(){return ""}};
""" + staged
    replace('isdkSrc="//pro-cdn-sdk.kurogame.com/pro/web-sdk/1.x/kr-sdk.js"',
            'isdkSrc="https://pro-cdn-sdk.kurogame.com/pro/web-sdk/1.x/kr-sdk.js"',
            'Use HTTPS SDK script instead of inheriting custom wuwa scheme')
    replace('isdkCss="//pro-cdn-sdk.kurogame.com/pro/web-sdk/1.x/style.css"',
            'isdkCss="https://pro-cdn-sdk.kurogame.com/pro/web-sdk/1.x/style.css"',
            'Use HTTPS SDK stylesheet instead of inheriting custom wuwa scheme')
    replace('function getDictionaryAssetsHost(){const e=normalizeAssetsHost(readStoredDictionaryAssetsHost());return e&&e!==dictionaryAssetsHost&&(dictionaryAssetsHost=e),dictionaryAssetsHost}',
            'function getDictionaryAssetsHost(){if(!window.__MACOS_ONLINE__)return "wuwa://app/public";const e=normalizeAssetsHost(readStoredDictionaryAssetsHost());return e&&e!==dictionaryAssetsHost&&(dictionaryAssetsHost=e),dictionaryAssetsHost||"wuwa://app/public"}', 'Use live dictionary host with archived startup/offline fallback')
    replace('function shouldDeferRemoteDictionary(){return networkSnapshot.value.status==="offline"||networkSnapshot.value.status==="reconnecting"||networkSnapshot.value.status==="degraded"}',
            'function shouldDeferRemoteDictionary(){return window.__MACOS_ONLINE__&&(networkSnapshot.value.status==="offline"||networkSnapshot.value.status==="reconnecting"||networkSnapshot.value.status==="degraded")}', 'Respect network gate only in online mode')
    replace('function atlas(){const e={loading:!1,reload:!0};return jsonpClient.get("api/common/atlas",{},e)}',
            'function atlas(){const local=()=>fetch("wuwa://app/public/atlas.json").then(r=>r.json());if(!window.__MACOS_ONLINE__)return local();return jsonpClient.get("api/common/atlas",{},{loading:!1,reload:!0}).catch(error=>{if(isNetworkApiError(error))return local();throw error})}', 'Use live public atlas and archived network-error fallback')
    replace('n=await fetchDiagnosticJson("CONFIG","filter_order",t);',
            'n=await fetchDiagnosticJson("CONFIG","filter_order",t).catch(error=>{if(!window.__MACOS_ONLINE__)throw error;return fetch("wuwa://app/public/app/filter/filter-order.json").then(r=>r.json())});',
            'Keep official filter ordering available when the remote configuration is unavailable')
    network_start = staged[staged.index('function startNetworkMonitoring(){'):staged.index('function stopNetworkMonitoring(){')]
    replace(network_start, network_start.replace('function startNetworkMonitoring(){', 'function startNetworkMonitoring(){if(!window.__MACOS_ONLINE__){if(!started){started=true;setSnapshot({status:"offline",reason:"macos-local-only",retryAttempt:0})}return}'),
            'Preserve original network monitor with explicit offline audit mode')
    # Native path changes can cancel the only retry just after a failed probe.
    # Apply the minimum interval to its replacement without dropping that probe.
    schedule = staged[staged.index('function scheduleProbe('):staged.index('async function runHealthcheck(')]
    replace(schedule, '''function scheduleProbe(delay, trigger) {
        if (!started || retryTimer !== undefined || (delay === 0 && probeController)) return;
        if (delay === 0) {
            const elapsed = performance.now() - lastProbeStartedAt;
            delay = Math.max(0, IMMEDIATE_PROBE_DEDUPE_MS - elapsed);
        }
        retryTimer = window.setTimeout(() => {
            retryTimer = undefined;
            probeNetwork(trigger);
        }, delay);
    }''', 'Keep a pending health check when connectivity returns within the minimum probe interval')
    replace('lastProbeStartedAt=0,', 'lastProbeStartedAt=-Infinity,',
            'Allow the first network probe to run immediately')
    replace('lastProbeStartedAt=Date.now();', 'lastProbeStartedAt=performance.now();',
            'Measure spacing between probes with a monotonic clock')
    replace('const t=Math.max(0,IMMEDIATE_PROBE_DEDUPE_MS-(Date.now()-lastProbeStartedAt));scheduleProbe(t,e)',
            'scheduleProbe(0,e)', 'Use the same probe schedule for browser and native path changes')
    # Keep the existing network monitor; the new Windows collector can also be
    # called directly by request error handlers, so disable its entry point.
    diagnostics = staged[staged.index('function requestNetworkDiagnostics('):
                         staged.index('function initializeNetworkDiagnostics(')]
    replace(diagnostics, 'function requestNetworkDiagnostics(){}',
            'Disable Windows network diagnostics collection on macOS')
    replace('initializeNetworkDiagnostics(),offlineEpisodeActive=', 'offlineEpisodeActive=',
            'Do not install Windows diagnostics listeners')
    replace('function isAppUpdaterEnabled(){if(!isTauriRuntime())return!1;const e="true".toLowerCase();return e!=="false"&&e!=="0"}',
            'function isAppUpdaterEnabled(){return false}', 'Windows updater cannot install into the macOS bundle; do not claim an update check succeeded')
    replace('function buildAssetUrl(e,t){return ',
            'function buildAssetUrl(e,t){const local=window.__ORIGINAL_ASSET_MAP__?.[t.replace(/^\\//,"").split("?")[0]];if(local&&!(isLocalRoleAssetsHost(e)&&resolveLocalRoleAssetUrl(t)))return local;return ',
            'Resolve archived assets by explicit catalog mapping before original local fallback')
    # Expose original state and router only for native integration checks, no duplicated Vue implementation.
    replace('bootstrap();export{',
            '''window.__WUWA_ORIGINAL__={router,globalStore,loadDesktopCatSettings,persistDesktopCatSettings,showToast};
            async function startMacFrontend(){
                if(window.__ORIGINAL_NATIVE_LABEL__==="main"){
                    let position=null;
                    try{position=JSON.parse(localStorage.getItem("wuwatappo-main-window-outer-pos"))}catch{}
                    await window.__TAURI_INTERNALS__.invoke("restore_pet_display",{position});
                }
                await bootstrap();
            }
            startMacFrontend();export{''',
            'Expose actual original router/store for integration verification')
    replace('if(!e||!isApiSuccess(Number(s.code))||o?.active_device_id!=="legacy"||getCookie("infoToken")!==e)return s;',
            """if(!e||s.code==null||!isApiSuccess(Number(s.code))||!o||getCookie("infoToken")!==e)return s;
            if(o.active_device_id!=="legacy"){
                if(window.__ORIGINAL_NATIVE_LABEL__==="main"&&window.__MACOS_RESTORE_DEVICE__&&!restoreChecked){
                    restoreChecked=true;
                    try{
                        const active=await restoreMacDevice(e,o);
                        if(active&&getCookie("infoToken")===e)o.active_device_id=active;
                    }catch{writeLog("warn","[DEVICES] stage=restore")}
                }
                return s;
            }""", 'Check restored Mac sessions missing the explicit legacy marker once at startup')
    replace('const pendingDeviceUpdates=new Map;', """const pendingDeviceUpdates=new Map;
        let restoreChecked=false;
        function noActiveDevice(data){
            return data&&typeof data==="object"&&!Array.isArray(data)&&
                (data.active_device_id==null||data.active_device_id===""||data.active_device_id==="legacy")&&
                (data.device_id==null||data.device_id===""||data.device_id==="legacy")&&
                data.is_active!==0&&data.is_active!==false&&data.is_active!=="0";
        }
        function emptyDeviceList(data){
            return noActiveDevice(data)&&Array.isArray(data.devices)&&data.devices.length===0&&
                (data.count==null||data.count===0)&&!data.pending_device_id;
        }
        async function restoreMacDevice(session,profile,list){
            const current=()=>session&&getCookie("infoToken")===session&&!isDeviceSessionSleeping();
            if(!window.__MACOS_ONLINE__||!window.__MACOS_RESTORE_DEVICE__||!current()||
                (profile!==undefined&&!noActiveDevice(profile))||pendingDeviceUpdates.has(session))return;
            if(!await invoke("begin_device_migration"))return;
            let success=false;
            try{
                if(!current())return;
                const options={expectedInfoToken:session};
                if(profile===undefined){
                    const info=await jsonpClient.get("api/frontend/user/me",{},options);
                    if(!current()||info.code==null||!isApiSuccess(Number(info.code))||!noActiveDevice(info.data??info.result))return;
                }
                if(list===undefined){
                    const result=await jsonpClient.get("api/frontend/user/devices",undefined,options);
                    if(!current()||result.code==null||!isApiSuccess(Number(result.code)))return;
                    list=result.data??result.result;
                }
                if(!emptyDeviceList(list)||!current()||pendingDeviceUpdates.has(session))return;
                const task=migrateLegacyDevice(session).finally(()=>pendingDeviceUpdates.delete(session));
                pendingDeviceUpdates.set(session,task);
                const active=await task;
                if(!current()||!active||active==="legacy")return;
                success=true;
                return active;
            }finally{
                await invoke("finish_device_migration",{success});
            }
        }""", 'Only register a restored session after confirming an empty list and no active device')
    replace('function getDeviceList(e){const t={expectedInfoToken:e};return jsonpClient.get("api/frontend/user/devices",void 0,t)}',
            """async function getDeviceList(session,retry=true){
                let response;
                try{
                    response=await jsonpClient.get("api/frontend/user/devices",undefined,{expectedInfoToken:session});
                }catch(error){
                    writeLog("warn",`[DEVICES] stage=request status=${parseHttpStatus(error)??0} code=${parseApiErrorCode(error)??0}`);
                    throw error;
                }
                if(getCookie("infoToken")!==session)return response;
                const code=Number(response?.code);
                if(response?.code==null||!Number.isFinite(code)||(isApiSuccess(code)&&response.data===undefined&&response.result===undefined)){
                    writeLog("warn","[DEVICES] stage=envelope");
                    const error=new Error("Invalid device response");
                    showApiErrorToast(error,"登录设备接口返回的数据不完整，请稍后重试");
                    throw error;
                }
                const data=response.data??response.result;
                if(retry&&window.__MACOS_RESTORE_DEVICE__&&isApiSuccess(code)&&emptyDeviceList(data)){
                    const active=await restoreMacDevice(session,undefined,data);
                    if(active&&getCookie("infoToken")===session)return getDeviceList(session,false);
                }
                return response;
            }""", 'Preserve device request errors and identify missing API envelopes without logging user data')
    replace('async function openAccountDevicesWindow(e){const t=parseLoginDeviceLimit(e);if(!t)throw new Error("Invalid device list response");const n={...t,pendingDeviceId:"",accountSession:!0};await invoke("open_login_devices_window",{payload:n})}',
            """async function openAccountDevicesWindow(data){
                const list=parseLoginDeviceLimit(data);
                const count=Array.isArray(data?.devices)?data.devices.length:-1;
                if(!list){
                    writeLog("warn",`[DEVICES] stage=parse rows=${count}`);
                    showToast(count===0?"当前账号暂无可显示的登录设备":"无法识别登录设备列表，请稍后重试");
                    return;
                }
                try{
                    await invoke("open_login_devices_window",{payload:{...list,pendingDeviceId:"",accountSession:true}});
                }catch{
                    writeLog("warn",`[DEVICES] stage=window rows=${count}`);
                    showToast("无法打开登录设备窗口，请重启应用后重试");
                }
            }""", 'Distinguish empty device lists, invalid responses and window errors from network failures')
    # Preserve the release's synchronous token API, backed by the native Keychain.
    cookie_start = staged.index('getCookie=e=>{const t=`kuro_${e}=`')
    cookie_end = staged.index(',throttle$1=', cookie_start)
    replace(staged[cookie_start:cookie_end],
            'getCookie=e=>window.__MACOS_SESSION__.get(e),setCookie=(e,t,n)=>window.__MACOS_SESSION__.set(e,t,n)',
            'Adapt Secure cookies unsupported by custom WKURLScheme to shared Keychain session')
    replace('applyClickReportSuccess(e,t){const n=parseClickCount(e);this.userInfo&&(this.userInfo={...this.userInfo,total_click_count:n}),this.setLocalClickCount(Math.max(0,this.localClickCount-(t??this.localClickCount))),this.serverClickSpend=0}',
            'applyClickReportSuccess(e,t){const n=this.cumulativeClickCount,s=Math.max(this.serverClickTotal,parseClickCount(e));this.userInfo&&(this.userInfo={...this.userInfo,total_click_count:s}),this.setLocalClickCount(isFrozenClickCount(s)?0:Math.max(0,n-s,this.localClickCount-(t??this.localClickCount))),this.serverClickSpend=0}',
            'Keep clicks received while a report is in flight and never roll back a newer confirmed total')
    entry.write_text(staged)
    main_file = target / 'assets/index-D6nMp6kH.js'
    main_text = main_file.read_text()
    room_drag_handlers = """let macRoomDragPointer = null;
    function beginMacRoomDrag(member, event) {
        if (!window.__MACOS_DIRECT_MOUSE__ || !event.isPrimary || event.button !== 0 ||
            macRoomDragPointer !== null || !$.value || B.value || j.value || qr(member.id)) return;
        const shell = event.currentTarget;
        Mc(member, event.clientX, event.clientY, shell);
        if (Nt.value !== member.id) return;
        macRoomDragPointer = { id: event.pointerId, shell };
        shell.setPointerCapture(event.pointerId);
        event.preventDefault();
    }
    function moveMacRoomDrag(event) {
        if (event.pointerId === macRoomDragPointer?.id && !B.value && !Rn.value) {
            dh(event.clientX, event.clientY);
        }
    }
    function finishMacRoomDrag(event) {
        if (event.pointerId !== macRoomDragPointer?.id) return;
        if (event.type === "pointerup") moveMacRoomDrag(event);
        clearMacRoomDrag();
    }
    function clearMacRoomDrag() {
        macRoomDragPointer = null;
        Pc();
        En(false);
    }
    function removeMacRoomDragShell(vnode) {
        if (macRoomDragPointer?.shell === vnode.el) clearMacRoomDrag();
    }
    """
    bag_loader = main_text[main_text.index('let He=null;async function Et(){if(!(me.value||St()))'):
                           main_text.index('let ht=null;async function _t(){return ht||')]
    for before, after, reason in [
        (bag_loader, '''let He = null, bagSession = null;
        async function Et() {
            if (me.value || St()) return;
            if (!A.isLoggedIn) { He = null; bagSession = null; N.value = false; ge(); return; }
            const session = We("infoToken");
            if (He && bagSession === session) return He;
            bagSession = session;
            E.value = true;
            const isCurrent = () => A.isLoggedIn && !me.value && !St() && We("infoToken") === session;
            const read = (async () => {
                try {
                    const result = tt(await Yg());
                    if (isCurrent()) { S.value = Wg(result); N.value = false; }
                } catch (error) {
                    if (!isCurrent()) return;
                    N.value = true;
                    const code = go(error);
                    if (code === 10002 || code === 10003) return {authError: error};
                    if (!ll(error)) console.warn("[bagList] load failed", error);
                }
            })();
            He = read;
            try { return await read; }
            finally { if (He === read) { He = null; E.value = false; } }
        }''', 'Only share and apply inventory reads from the active session'),
        ('const Z=await(async()=>{const Ie=await Et();if(Ie)throw Ie.authError;if(d!==In||St())return;const Ye=await wg(',
         '''const chestSession = We("infoToken");
         const bagBeforeClaim = await Promise.race([
             Et().then(result => {
                 if (result?.authError) throw result.authError;
                 return N.value ? null : S.value;
             }),
             M.then(() => null)
         ]);
         if (!chestSession || We("infoToken") !== chestSession || d !== In || St()) return;
         const Z=await(async()=>{const Ye=await wg(''',
         'Bound the read-only pre-claim inventory lookup by the existing chest animation'),
        ('fe=tt(Ye);if(d!==In||St())return;em(e);const wt=', '''fe=tt(Ye);
         if (d !== In || St() || We("infoToken") !== chestSession) return {ok:false, reason:"session_changed"};
         em(e);const wt=''',
         'Keep a claim response from changing the balance of a replacement session'),
        ('if(await M,!Z)return;if(!Z.ok){if(Z.reason==="click_consume")',
         'await M;if(!Z||d!==In||St()||We("infoToken")!==chestSession||Z.reason==="session_changed")return;if(!Z.ok){if(Z.reason==="click_consume")',
         'Present a chest result only to the account that opened it'),
        ('await im(Z.assetType,Z.assetName,Z.data.rarity_type,Z.data.asset_id)',
         'await im(Z.assetType,Z.assetName,Z.data.rarity_type,Z.data.asset_id,bagBeforeClaim)',
         'Pass the inventory seen before claiming to the reward notification'),
        ('async function im(e,t,n,l){', 'async function im(e,t,n,l,bagBeforeClaim){',
         'Keep reward presentation independent of concurrent inventory refreshes'),
        ('const M=lm(l,w,d),W=Df(', 'const M=bagBeforeClaim ? lm(l,w,d,bagBeforeClaim) : null,W=Df(',
         'Only classify rewards when pre-claim inventory is available'),
        ('function lm(e,t,n){', 'function lm(e,t,n,bagBeforeClaim){',
         'Use the pre-claim snapshot for ownership checks'),
        ('!dl(l)&&S.value.some(W=>W.asset_id===l', '!dl(l)&&bagBeforeClaim.some(W=>W.asset_id===l',
         'Check reward ownership by asset ID in the snapshot'),
        ('return d?S.value.some(M=>{if((M.quantity??0)<=0)', 'return d?bagBeforeClaim.some(M=>{if((M.quantity??0)<=0)',
         'Check reward ownership by asset name in the same snapshot'),
        ('function sm(e){if(e.isDuplicate)', 'function sm(e){if(e.isDuplicate===null)return "";if(e.isDuplicate)',
         'Omit the ownership hint when inventory could not be checked in time'),
        ('const ie=G();await ne(ie)', '''void (async () => {
             // An in-flight read may have started before the reward was issued.
             if (He) await He;
             if (d === In && !St() && We("infoToken") === chestSession) await ne(G());
         })().catch(error => console.warn("[bagList] post-claim refresh failed", error))''',
         'Refresh inventory after the claim without holding the chest interaction lock'),
        ('function Mc(e,t,n,l){', room_drag_handlers + 'function Mc(e,t,n,l){',
         'Drag room members through the WebKit window without global input permission'),
        ('"data-room-cat-ui-hidden":qr(n.id)?"true":"false",style:$t(ch(n,l))',
         '"data-room-cat-ui-hidden":qr(n.id)?"true":"false",style:$t(ch(n,l)),'
         'onPointerdown:event=>beginMacRoomDrag(n,event),onPointermove:moveMacRoomDrag,'
         'onPointerup:finishMacRoomDrag,onPointercancel:finishMacRoomDrag,'
         'onLostpointercapture:finishMacRoomDrag,onVnodeBeforeUnmount:removeMacRoomDragShell',
         'Capture the drag on the selected room member until release or cancellation'),
        ('async function mf(e,t,n,l,d){', 'async function mf(e,t,n,l,d){if(window.__MACOS_DIRECT_MOUSE__)return;',
         'Avoid dispatching duplicate local mouse gestures from the global input monitor'),
        ('{const n=cn(t.payload.x,t.payload.y);n&&dh(n.x,n.y);return}',
         '{if(!window.__MACOS_DIRECT_MOUSE__){const n=cn(t.payload.x,t.payload.y);n&&dh(n.x,n.y)}return}',
         'Use window pointer coordinates for room members during a macOS drag'),
        ('await mf(n,l,Rt.value,Ot.value,t.payload.memberId),Pc(),await Uh()',
         'await mf(n,l,Rt.value,Ot.value,t.payload.memberId),window.__MACOS_DIRECT_MOUSE__||Pc(),await Uh()',
         'Leave room member drag completion to the captured pointer event on macOS'),
    ]:
        if main_text.count(before) != 1:
            raise ValueError(f'Original pointer dispatch patch drift: {reason}')
        main_text = main_text.replace(before, after)
        patches.append({'file': main_file.name, 'reason': reason, 'before': before, 'after': after})
    reset_before = 'const Ao=new Set,Aa=new Set;'
    if main_text.count(reset_before) != 1:
        raise ValueError('Original key-state reset patch drift')
    main_text = main_text.replace(reset_before, reset_before + 'window.__MACOS_RESET_INPUT__=()=>{Ao.clear();Aa.clear();tu()};')
    game_mode_start = main_text.index('function Ka(e){Yn=null,Qn({gameMode:e})')
    game_mode_end = main_text.index('function Qr(){', game_mode_start)
    game_mode_before = main_text[game_mode_start:game_mode_end]
    game_mode_after = """let followSystemGameMode=window.__MACOS_SYSTEM_GAME_MODE__?.enabled===true,systemGameModeActive=null;
    function updateSystemGameMode(state){
        if(!followSystemGameMode)systemGameModeActive=null;
        followSystemGameMode=state.enabled===true;
        if(typeof state.active==="boolean")systemGameModeActive=state.active;
        if(!followSystemGameMode){
            void Tt("set_macos_effective_game_mode",{enabled:null}).catch(()=>{});
            return;
        }
        if(systemGameModeActive===null)return;
        const value=systemGameModeActive;
        Yn=null;Qn({gameMode:value});
        en.value=value;
        void Tt("set_macos_effective_game_mode",{enabled:value}).catch(()=>{});
        qg(value);
    }
    function receiveSystemGameMode(event){updateSystemGameMode(event.detail)}
    function Ka(e){
        if(followSystemGameMode)return;
        Yn=null;Qn({gameMode:e});
        en.value=e;
        Lf("game_mode",e);
        qg(e);
    }
    function mv(e){
        if(followSystemGameMode||!dt().autoGameModeOnFullscreen){ba=false;return}
        if(e!==ba){ba=e;if(en.value!==e)Ka(e)}
    }
    """
    for before, after, reason in [
        ('L.value=L.value.map(M=>M.preset_id===e?l:M),X.value===e&&ze(),pt(Ve("bags_preset_saved"))',
         'L.value=L.value.map(M=>M.preset_id===e?l:M),pt(Ve("bags_preset_saved"))',
         'Keep the selected preset after saving so later appearance edits can update the same slot'),
        # WebKit may cache a font copy for every distinct text run. Reuse glyph runs.
        ('Ee("div",X0,yi(eh.value),1)',
         'Ee("div",X0,[(Re(!0),qe(co,null,uo(Array.from(yi(eh.value)),(glyph,index)=>(Re(),qe("span",{key:index,style:"display:inline-block"},yi(glyph),1))),128))])',
         'Bound desktop counter font cache to individual glyphs'),
        ('Pe(k,e=>{', 'Pe(k,e=>{void Tt("set_macos_pointer_monitoring",{enabled:!e}).catch(()=>{});',
         'Apply pointer monitoring preference changes in AppKit'),
        ('window.addEventListener("pet-toast-geometry-changed",gf);',
         'window.addEventListener("pet-toast-geometry-changed",gf);void Tt("set_macos_pointer_monitoring",{enabled:!k.value}).catch(()=>{});',
         'Apply saved pointer monitoring preference on start'),
        (game_mode_before, game_mode_after, 'Synchronize Tappo with both system Game Mode states'),
        ('us=await ug(t=>{en.value!==t&&(Yn=null),en.value=t}),', """us=await ug(t=>{if(!followSystemGameMode){en.value!==t&&(Yn=null);en.value=t}}),
         window.addEventListener("macos-system-game-mode",receiveSystemGameMode),
         await Tt("get_macos_game_mode").then(updateSystemGameMode).catch(()=>{}),""",
         'Ignore manual mode events while following the system'),
        ('window.removeEventListener("pet-toast-geometry-changed",gf),',
         'window.removeEventListener("macos-system-game-mode",receiveSystemGameMode),window.removeEventListener("pet-toast-geometry-changed",gf),',
         'Remove the system state listener when the desktop view unmounts'),
        ('"tray-toggle-game-mode",()=>{Oe()||Ka(!dt().gameMode)}',
         '"tray-toggle-game-mode",()=>{Oe()||followSystemGameMode||vv()}', 'Toggle the effective mode from the tray'),
    ]:
        if main_text.count(before) != 1:
            raise ValueError(f'Original main view patch drift: {reason}')
        main_text = main_text.replace(before, after)
        patches.append({'file': main_file.name, 'reason': reason, 'before': before, 'after': after})
    main_file.write_text(main_text)
    patches.append({'reason': 'Recover key state after permission loss or sleep without inventing click counts', 'file': main_file.name, 'before': reset_before})

    panel_file = target / 'assets/index-Bf6bMMDu.js'
    panel_text = panel_file.read_text()
    # Show the actual screen number during fallback. With only one screen, keep the
    # switch button available so the user can explicitly make that screen the preference.
    switch_file = target / 'assets/switchDisplayMonitor-Dqw3HSV8.js'
    for path, before, after in [
        (switch_file, 'if(d.length<=1)return h("DISPLAY","switch_skipped"',
         'if(!d.length||(d.length===1&&!await u("is_pet_display_disconnected")))return h("DISPLAY","switch_skipped"'),
        (panel_file, 'ae=y(1),re=y(1)', 'ae=y(1),canAdoptScreen=y(!1),re=y(1)'),
        (panel_file, 'ae.value=f.length,re.value=await ea(f)',
         'ae.value=f.length,re.value=await ea(f),canAdoptScreen.value=f.length===1&&await Gt("is_pet_display_disconnected")'),
        (panel_file, 'ae.value>1?(c(),p("button",{key:0,type:"button",class:"setting-btn btn-screen"',
         '(ae.value>1||(ae.value===1&&canAdoptScreen.value))?(c(),p("button",{key:0,type:"button",class:"setting-btn btn-screen"'),
        (panel_file, 'ge.value.length<=1||await ta()', 'await ta()'),
    ]:
        source_text = path.read_text()
        if source_text.count(before) != 1:
            raise ValueError(f'Display switch adapter drift: {before}')
        path.write_text(source_text.replace(before, after))
        patches.append({'file': path.name, 'reason': 'Allow explicit selection after display disconnect',
                        'before': before, 'after': after})
    # Reuse the version row and status messages with the macOS Release check.
    panel_text = panel_file.read_text()
    handler_start = panel_text.index('async function _n(){')
    handler_end = panel_text.index('et(async()=>{bn();', handler_start)
    handler_before = panel_text[handler_start:handler_end]
    handler_after = """async function _n(){
        if(!Ve||He.value)return;
        He.value=true;
        Ee.value=s("setting_version_checking");
        try{
            const result=await Gt("check_mac_release");
            if(result.kind==="available")Ee.value="";
            else if(result.kind==="none")Ee.value=s("setting_version_latest",{version:result.currentVersion});
            else if(result.kind==="disabled")Ee.value=s("setting_version_disabled");
            else Ee.value=s("setting_version_check_failed");
        }catch{
            Ee.value=s("setting_version_check_failed");
        }finally{
            He.value=false;
        }
    }"""
    follow_row = """systemMode.value?.supported?(c(),p("div",Hl,[
        e("div",Wl,[
            e("div",Kl,String(B.value).startsWith("zh")?"跟随 macOS 游戏模式":"Follow macOS Game Mode",1),
            e("div",Gl,String(B.value).startsWith("zh")?"自动同步系统游戏模式的开启和关闭状态。":"Keep Tappo in sync when macOS Game Mode turns on or off.",1)
        ]),
        e("div",zl,[e("label",Yl,[
            e("input",{type:"checkbox",checked:systemMode.value.enabled,disabled:systemModeBusy.value,
                "aria-label":String(B.value).startsWith("zh")?"跟随 macOS 游戏模式":"Follow macOS Game Mode",
                onMousedown:M(()=>{},["stop"]),onChange:setSystemMode},null,8,["checked","disabled","aria-label"]),
            e("span",{class:"setting-slider"})
        ])])
    ])):z("",!0),"""
    for before, after, reason in [
        ('set:a=>{oe({type:"set-room-id-input",value:a})}',
         'set:a=>{m.value&&(m.value={...m.value,roomIdInput:a});oe({type:"set-room-id-input",value:a})}',
         'Echo room input locally before asynchronous WK snapshot acknowledgement'),
        ('Ve=Yn(),He=y(!1)', 'Ve=window.__MACOS_ONLINE__===true,He=y(!1)',
         'Enable the macOS release button only in the online edition'),
        ('g(i(s)("setting_version_check_btn"))',
         'g(Ie.value&&!He.value?(String(B.value).startsWith("zh")?"立即更新":"Update Now"):i(s)("setting_version_check_btn"))',
         'Offer installation when a newer release is already known'),
        (handler_before, handler_after, 'Check GitHub releases via the native bridge from the settings button'),
        ('function fn(){', """const systemMode=y(null),systemModeBusy=y(false);
        let unlistenEffectiveMode;
        async function setSystemMode(event){
            systemModeBusy.value=true;
            try{systemMode.value=await Gt("set_follow_macos_game_mode",{enabled:event.target.checked})}
            catch{event.target.checked=!!systemMode.value?.enabled;Pe(String(B.value).startsWith("zh")?"无法更新游戏模式设置":"Could not update Game Mode settings")}
            finally{systemModeBusy.value=false}
        }
        function reflectEffectiveMode(value){
            const effective=value??fn().gameMode;
            if(effective!==j.value){ze=true;j.value=effective;me(()=>{ze=false})}
        }
        function fn(){""", 'Add macOS Game Mode setting state'),
        ('gameMode:j.value,showTaskbarIcon:', 'showTaskbarIcon:', 'Do not persist stale mode during unrelated setting changes'),
        ('ot("game_mode",j.value),Ye(),Io(j.value)', 'ot("game_mode",j.value),vt({gameMode:j.value}),Io(j.value)', 'Persist manual Game Mode only on toggle'),
        ('D=!0,K=!0,await $t(!1),', """unlistenEffectiveMode=await Fs("macos-effective-game-mode",event=>reflectEffectiveMode(event.payload));
        systemMode.value=await Gt("get_macos_game_mode").catch(()=>null);
        if(systemMode.value?.effective!=null)reflectEffectiveMode(systemMode.value.effective);
        D=!0,K=!0;await $t(!1),""", 'Subscribe to effective macOS Game Mode on settings mount'),
        ('bt(()=>{Ue=!0,Me?.()', 'bt(()=>{unlistenEffectiveMode?.();Ue=!0,Me?.()', 'Release the settings listener on unmount'),
        ('e("div",Hl,[e("div",Wl,[e("div",Kl,g(i(s)("setting_auto_game_mode_fullscreen"))',
         follow_row+'e("div",Hl,[e("div",Wl,[e("div",Kl,g(i(s)("setting_auto_game_mode_fullscreen"))', 'Show macOS Game Mode following in settings'),
        ('t[11]||(t[11]=k=>j.value=k),type:"checkbox",onMousedown:t[12]||(t[12]=M(()=>{},["stop"]))},null,544)',
         't[11]||(t[11]=k=>j.value=k),disabled:!!systemMode.value?.enabled,type:"checkbox",onMousedown:t[12]||(t[12]=M(()=>{},["stop"]))},null,552,["disabled"])', 'Disable manual Game Mode during system following'),
        ('checked:o.value,type:"checkbox",', 'checked:o.value,disabled:!!systemMode.value?.enabled,type:"checkbox",', 'Disable fullscreen Game Mode during system following'),
        ('ql=["checked","aria-label"]', 'ql=["checked","aria-label","disabled"]', 'Update the fullscreen switch disabled state reactively'),
    ]:
        if panel_text.count(before) != 1:
            raise ValueError(f'Original panel patch drift: {reason}')
        panel_text = panel_text.replace(before, after)
        patches.append({'file': panel_file.name, 'reason': reason, 'before': before, 'after': after})
    panel_file.write_text(panel_text)
    # Keep the official selection dialog available without loading an account SDK.
    login_file = target / 'assets/login-D9Y2Kz9s.js'
    login_text = login_file.read_text()
    login_patches = [
        ('Ne({link:[{rel:"stylesheet",href:He}]',
         'window.__MACOS_ONLINE__&&Ne({link:[{rel:"stylesheet",href:He}]',
         'Load original authentication SDK only online'),
        ('if(u==="online"){if(k(p)){Qe().then', 'if(window.__MACOS_ONLINE__&&u==="online"){if(k(p)){Qe().then',
         'Keep SDK initialization and recovery offline during audit'),
        ('window.addEventListener("cat-pass-login-overlay",K),n()});',
         'window.addEventListener("cat-pass-login-overlay",K),n()||window.__MACOS_SHOW_LOGIN_ONLY__||C()});',
         'Open original choice after mounting even if initial native open event preceded listeners'),
    ]
    for before, after, reason in login_patches:
        if login_text.count(before) != 1:
            raise ValueError(f'Original login placeholder patch drift: {reason}')
        login_text = login_text.replace(before, after)
        patches.append({'file': login_file.name, 'reason': reason, 'before': before, 'after': after})
    login_file.write_text(login_text)
    # Dictionaries and public gallery are official public snapshots, never simulated user inventory.
    snapshot = ROOT / 'vendor/wuwa-tappo-assets/data/来源快照/cn-1.0.7'
    public = target / 'public'
    public.mkdir()
    filter_config = source.parent / 'config/filter-order.json'
    filter_manifest = json.loads((filter_config.parent / 'manifest.json').read_text())
    if hashlib.sha256(filter_config.read_bytes()).hexdigest() != filter_manifest['sha256']:
        raise ValueError('Official filter order snapshot hash mismatch')
    (public / 'app/filter').mkdir(parents=True)
    shutil.copy2(filter_config, public / 'app/filter/filter-order.json')
    for path in snapshot.glob('dict-*.json'):
        shutil.copy2(path, public / path.name)
    shutil.copy2(snapshot / 'atlas.json', public / 'atlas.json')
    hosts = json.loads((snapshot / 'dict_host.json').read_text())
    hosts['url'] = {lang: f'wuwa://app/public/dict-{lang}.json' for lang in hosts['url']}
    (public / 'app/json-host').mkdir(parents=True)
    (public / 'app/json-host/dict_host.json').write_text(json.dumps(hosts))
    library = ROOT / 'vendor/wuwa-tappo-assets'
    catalog = json.loads((library / 'data/catalog.json').read_text())
    asset_map = {}
    folders = {'character_skin': 'character', 'accessory': 'accessory', 'emote': 'emote'}
    from urllib.parse import quote, urlsplit
    for item in catalog['items']:
        folder = folders[item['type']]
        for field, file in item['files'].items():
            rel = file['path']
            # Public gallery, role and expression resources retain purpose-specific paths.
            destination = target / 'library' / rel
            if not destination.exists():
                if hashlib.sha256((library / rel).read_bytes()).hexdigest() != file['sha256']:
                    raise ValueError(f'Archived public asset hash mismatch: {rel}')
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(library / rel, destination)
            url = 'wuwa://app/library/' + quote(rel)
            if field == 'atlas':
                asset_map[f'{folder}_atlas/{item["officialFilename"]}'] = url
            elif field == 'image':
                asset_map[f'{folder}/{item["officialFilename"]}'] = url
            if file.get('sourceUrl'):
                asset_map[file['sourceUrl'].split('?', 1)[0]] = url
                asset_map[urlsplit(file['sourceUrl']).path.lstrip('/')] = url
    (target / 'offline-assets.js').write_text('window.__ORIGINAL_ASSET_MAP__=' + json.dumps(asset_map, ensure_ascii=False) + ';')
    shutil.copy2(ROOT / 'original-adapter/tauri.js', target / 'tauri-adapter.js')
    shutil.copy2(ROOT / 'original-adapter/audit.js', target / 'audit.js')
    shutil.copy2(ROOT / 'original-adapter/session.js', target / 'session-adapter.js')
    shutil.copy2(ROOT / 'original-adapter/socket.js', target / 'socket-adapter.js')
    inventory = []
    for path in sorted(source.rglob('*')):
        if path.is_file():
            inventory.append({'path': str(path.relative_to(source)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    (target / 'adapter-manifest.json').write_text(json.dumps({'sourceFiles': inventory, 'entryPatches': patches}, ensure_ascii=False, indent=2))
    # Inventory all literal platform calls for the implementation and completion audit.
    candidates = set()
    plugins = set()
    routes = []
    for path in source.glob('assets/*.js'):
        text = path.read_text()
        plugins.update(re.findall(r'["\x27](plugin:[^"\x27`]+)["\x27]', text))
        for name in re.findall(r'\b\w+\("([a-z][a-z0-9_]+)"(?:,|\))', text):
            if '_' in name:
                candidates.add(name)
    routes = re.findall(r'\{path:"([^"\n]+)",name:"([^"\n]+)"', original)
    (ROOT / 'build').mkdir(exist_ok=True)
    (ROOT / 'build/original-inventory.json').write_text(json.dumps({
        'routes': routes, 'pluginCommands': sorted(plugins), 'candidateCommandsAndTranslationKeys': sorted(candidates)
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    import sys
    prepare(Path(sys.argv[1]))
