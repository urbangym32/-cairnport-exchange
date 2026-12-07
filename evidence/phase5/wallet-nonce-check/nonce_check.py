"""Phase 5 wallet-level checks for review findings m6 and H1 (isolated QA testnet, loopback only):
A: proposer exports multisig info between proposing and completing; B: proposer imports others' info in between;
C: proposer is handed a tampered co-signature first, then the genuine one. Does the proposal still complete?"""
import json, time, urllib.request, sys
def call(port, method, params=None, timeout=600):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json_rpc", json.dumps({"jsonrpc":"2.0","id":0,"method":method,"params":params or {}}).encode(), {"Content-Type":"application/json"})
    r = json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout))
    if "error" in r: raise RuntimeError(f"{method}@{port}: {r['error'].get('message')}")
    return r["result"]
def dother(path, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:38081/{path}", json.dumps(params or {}).encode(), {"Content-Type":"application/json"})
    return json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=600))
def height(): return call(38081,'get_info')['height']
MINER=open('/home/claude/p5/miner.addr').read().strip()
def mine(n):
    h=height(); dother('start_mining',{'miner_address':MINER,'threads_count':2,'do_background_mining':False,'ignore_battery':True})
    while height()<h+n: time.sleep(1)
    dother('stop_mining')
M,BU,SE,AR=38290,38291,38292,38293
P=[BU,SE,AR]
call(M,'open_wallet',{'filename':'miner','password':''}); call(M,'refresh')
print('miner unlocked', call(M,'get_balance')['unlocked_balance']/1e12)
tag=str(int(time.time()))
for p,n in zip(P,['b','s','a']): call(p,'create_wallet',{'filename':n+tag,'language':'English','password':''})
prep={p:call(p,'prepare_multisig',{'enable_multisig_experimental':True})['multisig_info'] for p in P}
made={p:call(p,'make_multisig',{'multisig_info':[prep[q] for q in P],'threshold':2,'password':''}) for p in P}
rnd={p:made[p]['multisig_info'] for p in P}; addr=None
for k in range(4):
    nxt={}
    for p in P:
        res=call(p,'exchange_multisig_keys',{'multisig_info':[rnd[q] for q in P if q!=p],'password':''}); nxt[p]=res.get('multisig_info',''); addr=res.get('address') or addr
    if all(call(p,'is_multisig')['ready'] for p in P): break
    rnd=nxt
call(M,'transfer',{'destinations':[{'address':addr,'amount':4*10**12},{'address':addr,'amount':4*10**12},{'address':addr,'amount':4*10**12}]})
mine(12)
def sync():
    for p in P: call(p,'refresh')
    for _ in range(2):
        info={p:call(p,'export_multisig_info')['info'] for p in P}
        for p in P: call(p,'import_multisig_info',{'info':[info[q] for q in P if q!=p]})
dest=call(M,'get_address')['address']
def propose(amount):
    return call(SE,'transfer',{'destinations':[{'address':dest,'amount':amount}],'subtract_fee_from_outputs':[0],'do_not_relay':True})['multisig_txset']
def finish(case, partial):
    try:
        m3=call(SE,'sign_multisig',{'tx_data_hex':partial})
        txid=call(SE,'submit_multisig',{'tx_data_hex':m3['tx_data_hex']})['tx_hash_list'][0]
        print(case,'COMPLETED',txid); mine(12); sync(); return True
    except Exception as e:
        print(case,'REFUSED',str(e)[:200]); return False
results={}
sync()
# A: export between proposal and completion
s=propose(1*10**12); call(SE,'export_multisig_info'); m2=call(BU,'sign_multisig',{'tx_data_hex':s})['tx_data_hex']
results['A_export_after_propose']=finish('A', m2)
# B: import others' info between proposal and completion
s=propose(1*10**12)
info={p:call(p,'export_multisig_info')['info'] for p in P}
call(SE,'import_multisig_info',{'info':[info[q] for q in P if q!=SE]})
m2=call(BU,'sign_multisig',{'tx_data_hex':s})['tx_data_hex']
results['B_import_after_propose']=finish('B', m2)
# C: tampered co-signature first, then the genuine one
s=propose(1*10**12)
m2=call(BU,'sign_multisig',{'tx_data_hex':s})['tx_data_hex']
bad=m2[:-80]+('0' if m2[-80]!='0' else '1')+m2[-79:]
try:
    call(SE,'sign_multisig',{'tx_data_hex':bad}); print('C tampered ACCEPTED (unexpected)')
except Exception as e: print('C tampered refused:', str(e)[:200])
results['C_genuine_after_tampered']=finish('C', m2)
# D: same proposal completed by the arbitrator's co-signature after the buyer's (second co-signature)
s=propose(1*10**12)
m2b=call(BU,'sign_multisig',{'tx_data_hex':s})['tx_data_hex']
try: m2a=call(AR,'sign_multisig',{'tx_data_hex':s})['tx_data_hex']
except Exception as e: m2a=None; print('D arbitrator co-sign refused:',str(e)[:160])
results['D_first_cosig']=finish('D1', m2b)
if m2a:
    try: call(SE,'sign_multisig',{'tx_data_hex':m2a}); print('D2 second co-signature ACCEPTED (unexpected)'); results['D_second_refused']=False
    except Exception as e: print('D2 second co-signature refused:', str(e)[:200]); results['D_second_refused']=True
print(json.dumps(results))
