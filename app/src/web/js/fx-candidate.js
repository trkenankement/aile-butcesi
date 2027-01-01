/* Native personal bank/cash movements; the server advertises schema support. */
function fxForeignAccount(account) {
  return Boolean(settings.account_currency_candidate && account?.currency && account.currency !== familyCurrency);
}
function fxSafeSumMinor(values) {
  let sum=0n;
  for (const value of values) {
    if (value==null) continue;
    if (!Number.isSafeInteger(value)) return null;
    sum+=BigInt(value);
  }
  const bound=BigInt(Number.MAX_SAFE_INTEGER);
  return sum < -bound || sum > bound ? null : Number(sum);
}
function fxUnavailableLabel(accounts, lower = false, aggregateRange = false) {
  if (aggregateRange || accounts.some(a=>a.valuation_problem==="out_of_range")) return lower ? "değerleme sınır dışında" : "Değerleme sınır dışında";
  return lower ? "kur eksik" : "Kur eksik";
}
function fxMinorMoney(minor, formatter=money) {
  if (minor==null) return "-";
  if (!Number.isSafeInteger(minor)) return "Değerleme sınır dışında";
  const amount=BigInt(Math.abs(minor)), fraction=String(amount%100n).padStart(2,"0");
  // Format the integer part and insert the exact minor digits; division by 100
  // can discard a cent even when the original integer is representable.
  const text=formatter.formatToParts(amount/100n).map(p=>p.type==="fraction" ? fraction : p.value).join("");
  return (minor<0 ? "−" : "")+text;
}
function fxMoney(minor,unit) {
  return fxMinorMoney(minor,new Intl.NumberFormat(document.documentElement.lang === "en" ? "en-GB" : "tr-TR",
    {style:"currency",currency:unit,currencyDisplay:"code",minimumFractionDigits:2,maximumFractionDigits:2}));
}
function exactFxMicro(raw) {
  const text=String(raw).trim().replace(",",".");
  if (!/^\d+(\.\d{1,6})?$/.test(text)) throw new Error("Kuru en fazla 6 ondalıkla, pozitif girin.");
  const [whole,frac=""]=text.split(".");
  const value=BigInt(whole)*1000000n+BigInt(frac.padEnd(6,"0"));
  if (value<=0n||value>9000000000000000n) throw new Error("Kur izin verilen aralıkta değil.");
  return Number(value);
}
function exactFxMinor(amount,rate) {
  if (!Number.isSafeInteger(amount)||amount<=0||!Number.isSafeInteger(rate)||rate<=0) throw new Error("Geçersiz tutar veya kur.");
  const value=(BigInt(amount)*BigInt(rate)+500000n)/1000000n;
  if (value<=0n||value>1000000000000n) throw new Error("Hesaplanan tutar izin verilen aralıkta değil.");
  return Number(value);
}
// Kur 6 ondalıklıdır; iki tutarın oranı bu kura yuvarlanıyorsa kuruş farkı kurun yuvarlamasındandır.
function fxPairMatches(source,target,rate) {
  const from=BigInt(source);
  return target===exactFxMinor(source,rate) || (2n*BigInt(target)*1000000n+from)/(2n*from)===BigInt(rate);
}
const FX_FIELD_IDS=["fx-target-amount","fx-transfer-rate","fx-transfer-date","fx-source-rate",
                    "fx-source-date","fx-target-rate","fx-target-date"];
function fxAccount(id) {return settings.accounts.find(a=>a.id===Number(id));}
function fxRestrictedLink(account){return fxForeignAccount(account)||Boolean(account?.foreign_transfer_history);}
function fxPairAllowed(source,target) {
  if (!fxForeignAccount(source)&&!fxForeignAccount(target)) return true;
  const eligible=(a)=>a?.fx_transfer_eligible===true;
  return eligible(source)&&eligible(target)&&source.id!==target.id&&source.owner_member_id===target.owner_member_id;
}
function fxContext() {
  const type=byId("transaction-type").value;
  const from=fxAccount(byId("transaction-account").value);
  const to=type==="transfer"?fxAccount(byId("transaction-target").value):null;
  if (!fxForeignAccount(from)&&!fxForeignAccount(to)) return null;
  return {type,from,to,source:from?.currency||familyCurrency,target:to?.currency||familyCurrency};
}
// Yazılan iki tutardan kur: 6 ondalığa yuvarlanır, sondaki sıfırlar yazılmaz.
function fxRateText(from,to) {
  if (![from,to].every(v=>Number.isSafeInteger(v)&&v>0)) return "";
  const rate=(2n*BigInt(to)*1000000n+BigInt(from))/(2n*BigInt(from));
  if (rate<=0n) return "";
  const decimals=String(rate%1000000n).padStart(6,"0").replace(/0+$/,"");
  return String(rate/1000000n)+(decimals ? (document.documentElement.lang==="en" ? "." : ",")+decimals : "");
}
// Yalnız boş ya da önceki hesaptan kalan kuru değiştirir; elle yazılan kur korunur.
function fillFxRates(ctx) {
  const source=Math.round(parseAmount(byId("transaction-amount").value)*100);
  const target=Math.round(parseAmount(byId("fx-target-amount").value)*100);
  const pair=ctx.type==="transfer"&&ctx.source!==ctx.target;
  const rates={"fx-transfer-rate":pair ? fxRateText(source,target) : ""};
  if (pair&&ctx.target===familyCurrency) rates["fx-source-rate"]=rates["fx-transfer-rate"];
  if (pair&&ctx.source===familyCurrency) rates["fx-target-rate"]=fxRateText(target,source);
  Object.entries(rates).forEach(([id,text])=>{
    const field=byId(id);
    if (field===document.activeElement || (field.value && field.value!==text && field.value!==field.dataset.auto)) return;
    field.value=field.dataset.auto=text;
  });
}
function syncFxForm() {
  const box=byId("fx-details");
  if (!box) return;
  const ctx=fxContext();
  box.hidden=!ctx;
  if (!settings.account_currency_candidate) return;
  byId("transaction-amount-label").textContent="Tutar ("+(ctx?.source||familyCurrency)+")";
  if (!ctx) {
    byId("save-again").hidden=Boolean(editingId);
    return;
  }
  // Candidate foreign movement is one explicit movement. Never retain a hidden repeat rule.
  byId("transaction-repeat").value="none";
  byId("repeat-field").hidden=true;
  byId("split-toggle").hidden=true;
  byId("save-again").hidden=true;
  const transfer=ctx.type==="transfer";
  byId("fx-target-field").hidden=!transfer;
  byId("fx-transfer-fields").hidden=!transfer || ctx.source===ctx.target;
  byId("fx-source-fields").hidden=ctx.source===familyCurrency;
  byId("fx-target-rate-fields").hidden=!transfer || ctx.target===familyCurrency || ctx.source===ctx.target;
  byId("fx-target-label").textContent="Hedef tutarı ("+ctx.target+")";
  byId("fx-transfer-label").textContent="1 "+ctx.source+" kaç "+ctx.target+"?";
  byId("fx-source-label").textContent="1 "+ctx.source+" kaç "+familyCurrency+"?";
  byId("fx-target-rate-label").textContent="1 "+ctx.target+" kaç "+familyCurrency+"?";
  for (const id of ["fx-transfer-date","fx-source-date","fx-target-date"]) {
    if (!byId(id).value) byId(id).value=byId("transaction-date").value;
  }
  fillFxRates(ctx);
  let summary=ctx.type==="transfer" ? (document.documentElement.lang==="en" ? "FX transfers work between tracked bank/cash accounts of the same member that no goal or investment is linked to. " : "Döviz transferi aynı üyenin, bakiyesi izlenen ve hedefe ya da yatırıma bağlı olmayan banka/nakit hesapları arasında yapılır. ") : "";
  summary+="Kaynak: "+ctx.source+(transfer?" · Hedef: "+ctx.target:"")+" · Rapor: "+familyCurrency;
  try {
    const entered=Math.round(parseAmount(byId("transaction-amount").value)*100);
    const sourceRate=ctx.source===familyCurrency?1000000:exactFxMicro(byId("fx-source-rate").value);
    const sourceReport=exactFxMinor(entered,sourceRate);
    summary+=" · Rapor karşılığı: "+fxMoney(sourceReport,familyCurrency);
    if(transfer) {
      const target=Math.round(parseAmount(byId("fx-target-amount").value)*100);
      const targetRate=ctx.target===familyCurrency?1000000:ctx.target===ctx.source?sourceRate:exactFxMicro(byId("fx-target-rate").value);
      const targetReport=exactFxMinor(target,targetRate);
      summary+=" · Hedef rapor: "+fxMoney(targetReport,familyCurrency);
      if(targetReport!==sourceReport)summary+=" · Kur farkı: "+fxMoney(targetReport-sourceReport,familyCurrency);
    }
  } catch {}
  byId("fx-summary").textContent=summary;
}
function applyFxPayload(body,entered) {
  const ctx=fxContext();
  if (!ctx) return;
  if (!ctx.from || !["transfer","income","expense"].includes(ctx.type) || (ctx.type==="transfer" && !ctx.to))
    throw new Error("Yalnız tekil döviz gelir, gider ve kişisel banka/nakit transferi desteklenir.");
  if (editingId || splitActive) throw new Error("Döviz işlemini düzenlemek veya bölmek desteklenmiyor.");
  const sourceRate=ctx.source===familyCurrency?1000000:exactFxMicro(byId("fx-source-rate").value);
  const copyRate=(prefix,rate,day)=>{if(!day)throw new Error("Kur tarihini girin."); body[prefix+"_rate_micro"]=rate;body[prefix+"_rate_date"]=day;};
  body.source_native_minor=entered;
  body.amount_minor=exactFxMinor(entered,sourceRate);
  if(ctx.source!==familyCurrency)copyRate("source_reporting",sourceRate,byId("fx-source-date").value);
  if(ctx.type==="transfer") {
    const target=Math.round(parseAmount(byId("fx-target-amount").value)*100);
    const transferRate=ctx.source===ctx.target?1000000:exactFxMicro(byId("fx-transfer-rate").value);
    if(ctx.source===ctx.target ? target!==entered : !fxPairMatches(entered,target,transferRate))throw new Error("Hedef tutarı ve transfer kuru uyuşmuyor.");
    body.target_native_minor=target;
    if(ctx.source!==ctx.target)copyRate("transfer",transferRate,byId("fx-transfer-date").value);
    if(ctx.target!==familyCurrency && ctx.target!==ctx.source)
      copyRate("target_reporting",exactFxMicro(byId("fx-target-rate").value),byId("fx-target-date").value);
  }
}
function syncFxAccountForm() {
  if(!settings.account_currency_candidate)return;
  if(byId("settings-account-currency").value!==familyCurrency) {
    byId("settings-track").checked=true;
    byId("settings-is-kasa").checked=false;
    byId("settings-saving").value="";
    byId("settings-real-field").hidden=true;
    byId("settings-interest-enabled").checked=false;
    toggleBalanceFields();
  }
}
