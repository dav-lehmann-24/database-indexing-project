import argparse
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pathlib import Path

matplotlib.use('Agg')


ROOT = Path(__file__).resolve().parents[2]
SIZES = [1000, 10000, 100000, 1000000]
LABELS = ['1k', '10k', '100k', '1M']
EXPS = ['E1','E2','E3','E4','E5']
NAMES = ['Email equality','City equality','Salary range','Combined query','Salary top 100']
DBS = ['mongodb','neo4j']
DISPLAY = {'mongodb':'MongoDB','neo4j':'Neo4j'}
COND = ['without_index','with_index']
CLABEL = ['Without index','With index']


def size_axis(ax):
    ax.set_xscale('log')
    ax.set_xticks(SIZES, LABELS)
    ax.minorticks_off()
    ax.set_xlabel('Dataset size (persons)')


def save(fig, target, name):
    fig.tight_layout()
    fig.savefig(target/f'{name}.pdf', bbox_inches='tight')
    plt.close(fig)


def latency(stats, target):
    for db in DBS:
        fig, axes = plt.subplots(2, 3, figsize=(10, 6), sharex=True)
        for ax, exp, name in zip(axes.flat, EXPS, NAMES):
            for cond, label, style in zip(COND, CLABEL, ['o-','s--']):
                d = stats[(stats.database==db)&(stats.experiment==exp)&(stats.condition==cond)].sort_values('dataset_size')
                x = d.dataset_size.to_numpy(); y = d.median_ms.to_numpy()
                line, = ax.plot(x, y, style, label=label, linewidth=1.6, markersize=4)
                ax.fill_between(x, d.q1_ms.to_numpy(),d.q3_ms.to_numpy(),alpha=.13,color=line.get_color())
            size_axis(ax); ax.set_yscale('log'); ax.set_title(f'{exp}: {name}'); ax.set_ylabel('Latency (ms)'); ax.grid(alpha=.2)
        handles, labels = axes.flat[0].get_legend_handles_labels()
        axes.flat[-1].axis('off'); axes.flat[-1].legend(handles, labels, loc='center', frameon=False)
        fig.suptitle(f'{DISPLAY[db]}: median end-to-end query latency (shading: IQR)')
        save(fig,target,f'latency_{db}')


def speedup(speed,target):
    fig, axes = plt.subplots(1,2,figsize=(10,4.2),sharey=True)
    for ax,db in zip(axes,DBS):
        for e,n in zip(EXPS,NAMES):
            d=speed[(speed.database==db)&(speed.experiment==e)].sort_values('dataset_size')
            ax.plot(d.dataset_size,d.speedup,'o-',label=f'{e}: {n}',markersize=4)
        size_axis(ax);ax.set_yscale('log');ax.axhline(1,color='0.5',linestyle=':');ax.grid(alpha=.2);ax.set_title(DISPLAY[db])
    axes[0].set_ylabel('Speedup (without / with index)')
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=3,fontsize=8,frameon=False)
    fig.subplots_adjust(bottom=.24)
    fig.tight_layout(rect=(0,.13,1,1));fig.savefig(target/'speedup_scaling.pdf',bbox_inches='tight');plt.close(fig)


def boxplots(raw,target):
    for db in DBS:
        fig,ax=plt.subplots(figsize=(8,4.5))
        d=raw[(raw.database==db)&(raw.dataset_size==1000000)]
        for j,(cond,label) in enumerate(zip(COND,CLABEL)):
            vals=[d[(d.experiment==e)&(d.condition==cond)].latency_ms.to_numpy() for e in EXPS]
            color=f'C{j}'
            bp=ax.boxplot(vals,positions=np.arange(5)+(-.18 if j==0 else .18),widths=.3,patch_artist=True,manage_ticks=False,
                          boxprops={'facecolor':color,'alpha':.35},medianprops={'color':color},flierprops={'markersize':2,'markeredgecolor':color})
            ax.plot([],[],color=color,linewidth=5,alpha=.5,label=label)
        ax.set_xticks(range(5),EXPS);ax.set_yscale('log');ax.set_ylabel('Latency (ms)');ax.set_xlabel('Experiment');ax.legend(frameon=False)
        ax.set_title(f'{DISPLAY[db]}: latency distribution at 1 million persons (n=60 per box)');ax.grid(axis='y',alpha=.2)
        save(fig,target,f'boxplots_{db}_1m')


def internal(metrics,target):
    for db in DBS:
        d=metrics[(metrics.database==db)&(metrics.dataset_size==1000000)]
        fig,ax=plt.subplots(figsize=(7.5,4.3));x=np.arange(5)
        # Show both orders separately, rather than silently averaging profile counts.
        for j,(order,cond,label) in enumerate([(o,c,f'{o.replace("_"," ")}, {l.lower()}') for o in ['baseline_first','indexed_first'] for c,l in zip(['without','with'],CLABEL)]):
            v=d[d.order==order].set_index('experiment').reindex(EXPS)[cond]
            ax.bar(x+(j-1.5)*.19,v,width=.18,label=label,hatch='' if j<2 else '//',color=f'C{j%2}',alpha=.8)
        ax.set_xticks(x,EXPS);ax.set_yscale('log');ax.set_ylabel('Documents examined' if db=='mongodb' else 'DB hits');ax.set_xlabel('Experiment');ax.set_title(f'{DISPLAY[db]}: profiled internal work at 1 million persons');ax.grid(axis='y',alpha=.2);ax.legend(fontsize=8,frameon=False,loc='upper center',bbox_to_anchor=(.5,-.20),ncol=2)
        save(fig,target,f'internal_work_{db}_1m')


def selectivity(speed,target):
    fig,axes=plt.subplots(1,2,figsize=(9,4),sharey=True)
    for ax,db in zip(axes,DBS):
        d=speed[(speed.database==db)&(speed.experiment!='E5')]
        for e in EXPS[:-1]:
            v=d[d.experiment==e];ax.scatter(100*v.result_fraction,v.speedup,label=e)
        ax.set_xscale('log');ax.set_yscale('log');ax.axhline(1,color='0.5',linestyle=':');ax.set_xlabel('Matching records (%)');ax.set_title(DISPLAY[db]);ax.grid(alpha=.2);ax.legend(frameon=False)
    axes[0].set_ylabel('Speedup');fig.suptitle('Result fraction vs. speedup (E5 excluded: LIMIT)');save(fig,target,'selectivity_speedup')


def order_comparison(order,target):
    fig,axes=plt.subplots(1,2,figsize=(9,4.4),sharex=True,sharey=True)
    for ax,db in zip(axes,DBS):
        d=order[order.database==db].pivot(index=['dataset_size','experiment'],columns='order',values='speedup').reset_index()
        for e in EXPS:
            v=d[d.experiment==e];ax.scatter(v.baseline_first,v.indexed_first,label=e)
        ax.set_xscale('log');ax.set_yscale('log');ax.set_title(DISPLAY[db]);ax.set_xlabel('Baseline-first speedup');ax.grid(alpha=.2)
        ax.plot([.6,500],[.6,500],':',color='0.5');ax.set_xlim(.6,500);ax.set_ylim(.6,500);ax.legend(frameon=False,fontsize=8)
    axes[0].set_ylabel('Indexed-first speedup');fig.suptitle('Comparison of the two execution orders');save(fig,target,'execution_order_comparison')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,default=ROOT/'results'/'analysis');p.add_argument('--output',type=Path,default=ROOT/'docs'/'paper'/'figures');a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    read=lambda name:pd.read_csv(a.input/f'{name}.csv')
    plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    latency(read('statistics'),a.output);speed=read('speedup');speedup(speed,a.output);boxplots(read('combined_results'),a.output);internal(read('internal_metrics'),a.output);selectivity(speed,a.output);order_comparison(read('speedup_by_order'),a.output)
    print(f'Generated 9 vector PDF figures in {a.output}')

if __name__ == '__main__':
    main()