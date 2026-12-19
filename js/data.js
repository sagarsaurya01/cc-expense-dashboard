// Loads transactions from Supabase (requires an authenticated session).
// txn_date is mapped to `date` so the views keep working unchanged.
async function loadTransactions(){
  const all = [];
  const size = 1000;
  let from = 0;
  try{
    while(true){
      const { data, error } = await sb
        .from('transactions')
        .select('card,month,txn_date,merchant,db,cr,fees,cost_centre,sub1,sub2,person')
        .order('txn_date', { ascending: true })
        .range(from, from + size - 1);
      if(error) throw error;
      all.push(...data);
      if(data.length < size) break;
      from += size;
    }
    return all.map(r => ({ ...r, date: r.txn_date }));
  }catch(e){
    console.error('Could not load transactions from Supabase', e);
    alert('Could not load data: ' + (e.message || e));
    return [];
  }
}

const fmt = n => (Number(n)||0).toLocaleString('en-IN',{maximumFractionDigits:0});
const fmt2 = n => '₹'+fmt(n);

// Month ordering for FY (Apr-26 ... Mar-27)
const FY_ORDER = ['Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec','Jan','Feb','Mar'];
function monthKey(m){
  const p=String(m).split('-'); const i=FY_ORDER.indexOf(p[0]);
  return (i<0?99:i);
}
