"""Reproduce the photon-count simulation and plots. No external images required."""
from pathlib import Path
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap

folder = Path(__file__).resolve().parents[1]/'TeachingDemo'/'Figures'
folder.mkdir(exist_ok=True)
bg = '#fafbf7'
ink = '#203b50'
teal, orange = '#007b80','#ba5427'
cmap = LinearSegmentedColormap.from_list('signal',['#0c223c','#154864','#117d82','#50bbab','#f5e592','#fff6c1'])
rng = np.random.default_rng(4860)
y,x = np.mgrid[0:76,0:188]
# Expectation in electrons at the shorter exposure. Average count 25.
mu = 25. + 10*np.sin(2*np.pi*(x/47 + .28*np.cos(y/16)))
def canvas(w,h):
    fig = Figure(figsize=(w,h),dpi=160,facecolor=bg)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0,0,1,1))
    ax.set_facecolor(bg)
    return fig,ax
def frame(ax):
    ax.spines[['top','right']].set_visible(False)
    ax.spines[['bottom','left']].set_color('#9eacb4')
    ax.tick_params(colors=ink,labelsize=14,length=3)
    ax.grid(axis='y',color='#d9e3e3')
    ax.set_axisbelow(True)
for k,name,color in [(1,'short',orange),(4,'long',teal)]:
    sample=rng.poisson(mu*k)/k
    fig,ax=canvas(7.52,3.04)
    ax.imshow(sample,vmin=7,vmax=43,cmap=cmap,interpolation='nearest')
    ax.set_axis_off()
    fig.savefig(folder/(name+'.png'))
    fig,ax=canvas(7.52,3.04)
    ax.set_position((.075,.19,.885,.77))
    frame(ax)
    ax.plot(sample[38],color=color,lw=1.5)
    ax.plot(mu[38],color=ink,lw=2.2)
    ax.set_xlim(0,187)
    ax.set_ylim(0,55)
    ax.set_yticks([0,25,50])
    ax.set_xticks([0,47,94,141,187])
    fig.savefig(folder/(name+'-line.png'))
for ratio, name in [(2.1,'noise'),(4.4,'wide')]:
    fig,ax=canvas(11,11/ratio)
    ax.set_position((.09,.21 if ratio>4 else .135,.875,.74 if ratio>4 else .83))
    frame(ax)
    signal=np.logspace(0,3,200)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.plot(signal,np.sqrt(signal),color=teal,lw=3.4,label='Shot noise')
    ax.plot(signal,np.full_like(signal,3),color=orange,lw=2.8,ls='--',label='Read noise')
    ax.plot(signal,np.sqrt(signal+9),color=ink,lw=3.2,label='Total noise')
    ax.set_xlim(1,1000)
    ax.set_ylim(.9,47)
    ax.set_xticks([1,10,100,1000],['1','10','100','1,000'])
    ax.set_yticks([1,3,10,30],['1','3','10','30'])
    ax.set_ylabel('RMS noise (e⁻)',color=ink,fontsize=15)
    ax.set_xlabel('Mean signal (e⁻)',color=ink,fontsize=15,labelpad=1)
    ax.legend(loc='upper left',ncol=1 if ratio<4 else 3,fontsize=13,labelcolor=ink,
              frameon=False,handlelength=1.7,columnspacing=1.05)
    ax.scatter([9],[3],color=orange,s=60,zorder=4)
    fig.savefig(folder/(name+'.png'))
