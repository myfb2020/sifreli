import json,sys,base64,urllib.request,urllib.error,wave,time
M=sys.argv[4] if len(sys.argv)>4 else 'gemini-3.8-flash-tts'
def oku(metin,ses,yol,model=M):
    g={"contents":[{"parts":[{"text":metin}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":{"languageCode":"tr-TR","voiceConfig":{"prebuiltVoiceConfig":{"voiceName":ses}}}}}
    r=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",json.dumps(g).encode(),{"Content-Type":"application/json"})
    try: d=json.load(urllib.request.urlopen(r,timeout=180))
    except urllib.error.HTTPError as e: print(e.code,e.read().decode()[:600]); return None
    p=d["candidates"][0].get("content",{}).get("parts",[{}])[0].get("inlineData")
    if not p: print(json.dumps(d)[:500]); return None
    b=base64.b64decode(p["data"]); print(ses,p["mimeType"],len(b),d.get("usageMetadata"))
    if b[:4]==b'RIFF': open(yol,'wb').write(b)
    else:
        w=wave.open(yol,'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b); w.close()
    return yol
if __name__=='__main__': oku(sys.argv[1],sys.argv[2],sys.argv[3])
