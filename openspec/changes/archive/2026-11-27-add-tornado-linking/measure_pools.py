import os, requests, time, json, sys
K=os.environ["ETHERSCAN_API_KEY"]; B="https://api.etherscan.io/v2/api"
OUT=sys.argv[1]
# optional resume: argv[2] = JSON {"pool": [from_block, deposits, withdrawals]}; only those blocks onward are counted
RESUME=json.loads(sys.argv[2]) if len(sys.argv)>2 else {}
calls=0
def call(**p):
    global calls
    for t in range(5):
        time.sleep(0.22); calls+=1
        r=requests.get(B,params={"chainid":1,"apikey":K,**p},timeout=60).json()
        res=r.get("result")
        if isinstance(res,list): return res
        if "rate limit" in str(res).lower(): time.sleep(1+t); continue
        if str(r.get("message","")).startswith("No "): return []
        raise SystemExit(f"error {r.get('message')} {str(res)[:200]}")
DEP="0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196"
POOLS={"0.1":"0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc","1":"0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936","10":"0x910cbd523d972eb0a6f4cae4618ad62622b39dbf","100":"0xa160cdab225685da1d56aa342ad8841c3b53f291"}
ROUTERS={"router":"0xd90e2f925da726b50c4ed8d0fb90ad053324f31b","proxy":"0x722122df12d4e14e13ac3b6895a86e84145b6967"}
out={}
LONDON=12965000
t0=time.time()
for name,a in POOLS.items():
    frm,d,w=RESUME.get(name,[0,0,0]); pages=0; first=last=None; dl=wl=0;
    while True:
        res=call(module="logs",action="getLogs",address=a,fromBlock=frm,toBlock="latest",page=1,offset=1000); pages+=1
        if not res: break
        full=len(res)==1000
        top=int(res[-1]["blockNumber"],16)
        if full:
            keep=[x for x in res if int(x["blockNumber"],16)<top]
            if not keep: raise SystemExit(f"block {top} has >=1000 logs")
            res=keep
        for x in res:
            b=int(x["blockNumber"],16); first=first if first is not None else b; last=b
            if x["topics"][0]==DEP:
                d+=1; dl+= b>=LONDON
            else:
                w+=1; wl+= b>=LONDON
        if not full: break
        frm=top
        print(name,frm,d,w,calls,round(time.time()-t0),flush=True)
    out[name]={"deposits":d,"withdrawals":w,"deposits_post_london":dl,"withdrawals_post_london":wl,"first_block":first,"last_block":last,"log_pages":pages,"resumed_from":RESUME.get(name,[None])[0]}
    json.dump(out,open(OUT,"w"),indent=1)
for name,a in {**ROUTERS,**{"pool"+k:v for k,v in POOLS.items()}}.items():
    sb=0; n=0; pages=0; first=None
    while True:
        res=call(module="account",action="txlist",address=a,startblock=sb,endblock=99999999,page=1,offset=10000,sort="asc"); pages+=1
        if not res: break
        full=len(res)==10000; top=int(res[-1]["blockNumber"])
        if first is None: first=int(res[0]["blockNumber"])
        if full: res=[x for x in res if int(x["blockNumber"])<top]
        n+=len(res)
        if not full: break
        sb=top
        print(name,sb,n,calls,round(time.time()-t0),flush=True)
    out[name+"_txlist"]={"txs":n,"pages":pages,"first_block":first}
    json.dump(out,open(OUT,"w"),indent=1)
out["calls"]=calls; out["seconds"]=round(time.time()-t0)
json.dump(out,open(OUT,"w"),indent=1); print(json.dumps(out,indent=1))
