"""Render the saved combined-model validation, without rerunning simulations."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

root=Path(__file__).resolve().parents[1]
source=root/'output/combined_btc_assessment'
with (source/'validation_runs.csv').open() as f:
    runs=[r for r in csv.DictReader(f) if r['price_series']=='last_trade']
with (source/'data_vs_model.csv').open() as f:
    observed={r['metric']:float(r['historical_value']) for r in csv.DictReader(f)
              if r['price_series']=='last_trade'}
fig,axes=plt.subplots(1,3,figsize=(10.8,3.8))
for ax,metrics,labels,scale,title in (
    (axes[0],['annualized_volatility'],['Volatility'],100,'(a) Annualized volatility (%)'),
    (axes[1],['acf_return_lag1','acf_abs_return_lag1'],['Returns','Absolute returns'],1,'(b) Lag-one autocorrelation'),
    (axes[2],['pearson_kurtosis'],['Kurtosis'],1,'(c) Pearson kurtosis'),
):
    values=[[scale*float(r[m]) for r in runs] for m in metrics]
    box=ax.boxplot(values,patch_artist=True,widths=.45)
    for patch in box['boxes']:patch.set(facecolor='#a8c5e3',alpha=.8)
    for i,m in enumerate(metrics,1):
        ax.scatter([i],[scale*observed[m]],color='#b73535',marker='D',s=35,zorder=4)
    ax.set_xticks(range(1,len(labels)+1),labels)
    ax.set_title(title,fontsize=10)
    ax.grid(axis='y',alpha=.2)
axes[1].axhline(0,color='grey',linewidth=.6)
axes[2].axhline(3,color='grey',linestyle=':',linewidth=.8)
fig.suptitle('Combined model and BTC/USDT daily returns: 2025 comparison',fontsize=12)
fig.legend(handles=[Line2D([0],[0],color='#789ac0',lw=7,label='Model: 30 validation seeds'),
                    Line2D([0],[0],marker='D',color='#b73535',lw=0,label='Observed BTC/USDT')],
           loc='lower center',ncol=2,frameon=False)
fig.tight_layout(rect=(0,.10,1,.91))
output=root/'docs/figures/combined_btc_assessment.png'
fig.savefig(output,dpi=180,bbox_inches='tight');plt.close(fig)
files=[source/'validation_runs.csv',source/'data_vs_model.csv',source/'assessment.json',Path(__file__)]
manifest=dict(figure=str(output.relative_to(root)),price_series='last_trade',validation_seeds=list(range(401,431)),
              sources_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
(output.with_name('combined_btc_assessment_manifest.json')).write_text(json.dumps(manifest,indent=2)+'\n')
print(output)
