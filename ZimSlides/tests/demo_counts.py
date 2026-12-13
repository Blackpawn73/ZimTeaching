"""Generate the illustrative plot in TeachingDemo/Photons with NumPy, SciPy and Matplotlib."""
from pathlib import Path
import numpy as np
from scipy.special import j1
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg

x,y = np.meshgrid(np.arange(59)-29,np.arange(59)-29)
u = np.hypot(x-.24,y+.17)*.389
counts = np.random.default_rng(4860).poisson(1.2 + 1250*(2*j1(u)/u)**2)
cmap = LinearSegmentedColormap.from_list('signal', ['#081a2d','#10304a','#0d5666',
    '#118385','#5fc2a4','#f0dfa0','#ffb464','#fff5cd'])
fig = Figure(figsize=(6,6),dpi=200,facecolor='#081a2d')
FigureCanvasAgg(fig)
ax = fig.add_axes((0,0,1,1))
ax.imshow(np.log1p(counts), vmin=0, vmax=np.log1p(1280), interpolation='nearest', cmap=cmap)
for p in np.arange(58)+.5:
    ax.axhline(p, color='#081a2d',lw=.48,alpha=.72)
    ax.axvline(p, color='#081a2d',lw=.48,alpha=.72)
ax.set_axis_off()
fig.savefig(Path(__file__).resolve().parents[1]/'TeachingDemo'/'Photons'/'counts.png')
