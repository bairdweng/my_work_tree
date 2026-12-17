#!/bin/bash
# 主图商品图批量导出
# 用法: export_main.sh "<主标题>" "<副标题或空>" "<输出目录>" [只导前N组]
# 例:  export_main.sh "日照金山" "" "$HOME/Desktop/日照金山_雪山"
#      export_main.sh "日照金山" "云开雾散·金山照顶" "$HOME/Desktop/日照金山_雪山" 1
# 输出文件: <主标题>_<序号>_<组名去数字>.jpg，如 义薄云天_01_中国红主图.jpg
set -e

TITLE="${1:?需要主标题，例如 日照金山}"
SUB="${2:-}"
OUT="${3:-$HOME/Desktop/${TITLE}}"
MAX="${4:-0}"

WORKSPACE="/Users/baird/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace"
PSD="/Users/baird/Desktop/mobile_case/毛笔字-新.psd"
JSX="/tmp/ps_export_main.jsx"
LOG="/tmp/ps_export_main.log"

[ -f "$PSD" ] || { echo "找不到 $PSD"; exit 1; }

cat > "$JSX" <<'JSXEOF'
#target photoshop
(function(){
  var old=app.displayDialogs; app.displayDialogs=DialogModes.NO;   // 必须！否则缺字体弹窗 -> 8007 用户取消
  var TITLE="__TITLE__", SUB="__SUB__", OUT="__OUT__", MAX=__MAX__;
  var d=app.open(new File("__PSD__")); app.activeDocument=d;

  // 刷新智能对象：必须在 psd 已打开的前提下保存源 psb，顺序反了导出永远是旧图案
  try{
    var psb=app.open(new File("/Users/baird/Desktop/mobile_case/公用图.psb"));
    psb.activeLayer=psb.layers[0];
    psb.layers[0].visible=false; psb.layers[0].visible=true;
    psb.save();
    app.activeDocument=psb; app.activeDocument=d;
  }catch(err){}

  var lg=new File("__LOG__"); lg.open("w");
  function P(s){ lg.writeln(s); lg.close(); lg.open("a"); }

  var out=new Folder(OUT); if(!out.exists) out.create();

  var skip={"安全区参考":1,"引用":1,"勿动":1};
  var i,n=d.layers.length, order=[];
  for(i=0;i<n;i++){ var L=d.layers[i];
    if(L.typename=="LayerSet" && !skip[L.name]) order.push(L); }
  if(MAX>0 && order.length>MAX) order=order.slice(0,MAX);
  P("groups="+order.length);

  // 只改「组内当前可见的那套文案」——每组挂着 20+ 套不同产品的文案，非可见的别碰
  function applyTitle(G, name){
    var cs=null;
    for(var k=0;k<G.layers.length;k++){ var S=G.layers[k];
      if(S.typename=="LayerSet" && S.visible && S.name!="主体"){ cs=S; break; } }
    if(!cs){ P(name+" no visible copy set"); return; }
    var tM=null,tS=null;
    (function dig(s){ for(var k=0;k<s.layers.length;k++){ var l=s.layers[k];
      if(l.typename=="LayerSet"){
        if(l.name=="主标题") for(var a=0;a<l.layers.length;a++) if(l.layers[a].kind==LayerKind.TEXT) tM=l.layers[a];
        if(l.name=="副标题") for(var b=0;b<l.layers.length;b++) if(l.layers[b].kind==LayerKind.TEXT) tS=l.layers[b];
        dig(l); } } })(cs);
    P("  copySet="+cs.name+" M="+(tM?"y":"n")+" S="+(tS?"y":"n"));
    if(tM){ try{ tM.textItem.contents="  "+TITLE+"\r"; P("  title ok"); }catch(e){ P("  title err "+e.message); } }
    if(tS && SUB!=""){ try{ tS.textItem.contents=SUB; P("  sub ok"); }catch(e){ P("  sub err "+e.message); } }
  }
  for(i=0;i<n;i++) if(d.layers[i].name=="4炫酷黑主图") applyTitle(d.layers[i], "4炫酷黑主图");

  var o=new ExportOptionsSaveForWeb(); o.format=SaveDocumentType.JPEG; o.quality=92;
  for(var j=0;j<order.length;j++){ var g=order[j];
    try{
      for(i=0;i<n;i++) d.layers[i].visible=(d.layers[i]==g);   // 一次只留一组
      var idx=(j+1<10?"0":"")+(j+1);
      var base=String(g.name).replace(/^\d+/,""); if(!base) base=g.name;   // 组名自带序号，去掉免重复
      d.exportDocument(new File(out.fsName+"/"+TITLE+"_"+idx+"_"+base+".jpg"), ExportType.SAVEFORWEB, o);
      P("OK "+idx+" "+g.name);
    }catch(e){ P("FAIL "+g.name+" "+e.message); }
  }
  P("ALLDONE"); lg.close();
  d.close(SaveOptions.DONOTSAVECHANGES);      // 母版不改盘
  app.displayDialogs=old;
  return "done";
})();
JSXEOF

python3 - "$JSX" "$TITLE" "$SUB" "$OUT" "$MAX" "$PSD" "$LOG" <<'PY'
import sys, io
jsx, title, sub, out, mx, psd, log = sys.argv[1:8]
s = io.open(jsx, encoding='utf-8').read()
for k, v in (("__TITLE__", title), ("__SUB__", sub), ("__OUT__", out),
             ("__MAX__", mx), ("__PSD__", psd), ("__LOG__", log)):
    s = s.replace(k, v)
io.open(jsx, 'w', encoding='utf-8').write(s)
PY

cd "$WORKSPACE/ps-mcp"
export HOME="$PWD/ps-home"
rm -f "$LOG"
osascript -e 'with timeout of 1500 seconds' \
  -e "tell application \"Adobe Photoshop 2025\" to do javascript file POSIX file \"$JSX\"" \
  -e 'end timeout' >/dev/null 2>&1 || true

echo "--- log ---"
iconv -f GBK -t UTF-8 "$LOG" 2>/dev/null || cat "$LOG"
echo "--- files in $OUT ---"
ls "$OUT"
