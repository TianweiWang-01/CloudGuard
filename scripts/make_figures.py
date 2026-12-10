"""Render the report figures from the collected experiment runs."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/figures'
SURFACE, INK, MUTED, GRID = '#fcfcfb', '#0b0b0b', '#52514e', '#d9d8d4'
BLUE, ORANGE, AQUA = '#2a78d6', '#eb6834', '#1baf7a'

plt.rcParams.update({
    'figure.facecolor': SURFACE, 'axes.facecolor': SURFACE, 'savefig.facecolor': SURFACE,
    'font.size': 9, 'axes.titlesize': 10, 'axes.labelsize': 9,
    'text.color': INK, 'axes.labelcolor': MUTED, 'xtick.color': MUTED, 'ytick.color': MUTED,
    'axes.edgecolor': GRID, 'grid.color': GRID, 'grid.linewidth': .6,
    'axes.titlelocation': 'left', 'axes.titlepad': 10, 'figure.dpi': 200,
    'lines.linewidth': 2, 'lines.markersize': 8,
})

def tidy(ax, xgrid=False):
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.spines['left'].set_color(GRID)
    ax.spines['bottom'].set_color(GRID)
    ax.grid(axis='x' if xgrid else 'y', alpha=.7)
    ax.set_axisbelow(True)

def load(run):
    return (json.loads((ROOT / f'experiments/runs/{run}/results.json').read_text()),
            json.loads((ROOT / f'experiments/runs/{run}/stages.json').read_text()))

def fig_saturation():
    runs = [('e1-baseline-r1', 10), ('e4-load50-r1', 50), ('e4-load100-r1', 100)]
    offered, processed, p50, target = [], [], [], []
    for run, goal in runs:
        r, _ = load(run)
        offered.append(r['producer']['actual_tps'])
        processed.append(r['processed_throughput_rps'])
        p50.append(r['latency']['in_cloud_seconds']['p50'])
        target.append(goal)
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.4), constrained_layout=True)

    limit = max(offered) * 1.08
    a.plot([0, limit], [0, limit], linestyle=(0, (4, 3)), color=GRID, linewidth=1.5, zorder=1)
    a.annotate('keeps up with input', (limit * .62, limit * .62), color=MUTED, fontsize=8,
               rotation=38, rotation_mode='anchor', va='bottom')
    a.plot(offered, processed, color=BLUE, marker='o', linestyle='none', zorder=3,
           markeredgecolor=SURFACE, markeredgewidth=2)
    for x, y in zip(offered, processed):
        a.annotate(f'{y:.1f}', (x, y), textcoords='offset points', xytext=(0, -16),
                   ha='center', color=INK, fontsize=8.5)
    a.axhline(23.5, color=ORANGE, linewidth=1.5, linestyle=(0, (2, 2)), zorder=2)
    a.annotate('ceiling 23.5 rec/s', (limit * .98, 25), ha='right', color=ORANGE, fontsize=8.5)
    a.set(xlabel='Offered load (records/s sent)', ylabel='Processed (records/s)',
          xlim=(0, limit), ylim=(0, limit))
    a.set_title('Throughput saturates at 23.5 records/s')
    tidy(a)

    # Categories are the target rates; the measured send rates (10.03, 50.32, 101.30) sit on
    # the left panel's x-axis, so rounding them here would read as a third, different number.
    bars = b.bar([str(t) for t in target], p50, color=BLUE, width=.55)
    for bar, value in zip(bars, p50):
        b.annotate(f'{value:.1f} s', (bar.get_x() + bar.get_width() / 2, value),
                   textcoords='offset points', xytext=(0, 4), ha='center', color=INK, fontsize=8.5)
    b.set(xlabel='Target offered load (records/s)', ylabel='Median in-cloud latency (s)')
    b.set_title('Latency grows once saturated')
    tidy(b)
    fig.savefig(OUT / 'fig1_saturation.png', bbox_inches='tight')
    plt.close(fig)

def fig_stages():
    r, _ = load('e1-baseline-r1')
    L = r['latency']
    labels = ['Model inference', 'DynamoDB write\n(steady state)', 'Total per record',
              'First write in a new\nexecution environment']
    values = [L['model_inference_ms']['p50'], L['dynamodb_write_ms_steady']['p50'], 42.5,
              L['first_write_per_cold_environment_ms'][0]]
    colors = [AQUA, BLUE, BLUE, ORANGE]
    fig, ax = plt.subplots(figsize=(7.2, 2.9), constrained_layout=True)
    bars = ax.barh(labels, values, color=colors, height=.6)
    for bar, value in zip(bars, values):
        text = f'{value:.3f} ms' if value < 1 else (f'{value:,.0f} ms' if value > 999 else f'{value:.1f} ms')
        ax.annotate(text, (value, bar.get_y() + bar.get_height() / 2),
                    textcoords='offset points', xytext=(6, 0), va='center', color=INK, fontsize=8.5)
    ax.set_xscale('log')
    ax.set_xlim(0.02, 40000)
    ax.set_xlabel('Time per record, log scale (ms)')
    ax.set_title('Inference is 0.09 % of per-record time; the serial write is 93 %')
    ax.invert_yaxis()
    tidy(ax, xgrid=True)
    fig.savefig(OUT / 'fig2_stage_breakdown.png', bbox_inches='tight')
    plt.close(fig)

def fig_batch():
    runs = [('e4-load100-r1', 10), ('e2-batch100-r1', 100), ('e2-batch500-r1', 500)]
    sizes, rps, per_invocation = [], [], []
    for run, size in runs:
        r, _ = load(run)
        sizes.append(str(size))
        rps.append(r['processed_throughput_rps'])
        per_invocation.append(r['processing_span_seconds'] / r['invocations'])
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.2), constrained_layout=True)

    bars = a.bar(sizes, rps, color=BLUE, width=.55)
    for bar, value in zip(bars, rps):
        a.annotate(f'{value:.1f}', (bar.get_x() + bar.get_width() / 2, value),
                   textcoords='offset points', xytext=(0, 4), ha='center', color=INK, fontsize=8.5)
    a.set(xlabel='Event source mapping batch size', ylabel='Processed (records/s)', ylim=(0, 34))
    a.set_title('A 50x larger batch does not raise throughput')
    tidy(a)

    bars = b.bar(sizes, per_invocation, color=BLUE, width=.55)
    for bar, value in zip(bars, per_invocation):
        b.annotate(f'{value:.1f} s', (bar.get_x() + bar.get_width() / 2, value),
                   textcoords='offset points', xytext=(0, 4), ha='center', color=INK, fontsize=8.5)
    b.axhline(30, color=ORANGE, linewidth=1.5, linestyle=(0, (2, 2)))
    b.text(.015, .935, '30 s function timeout', transform=b.transAxes,
           color=ORANGE, fontsize=8.5, va='bottom')
    b.set(xlabel='Event source mapping batch size', ylabel='Time per invocation (s)', ylim=(0, 34))
    b.set_title('But it consumes the timeout budget')
    tidy(b)
    fig.savefig(OUT / 'fig3_batch_size.png', bbox_inches='tight')
    plt.close(fig)

def fig_backlog():
    _, stages = load('e1-baseline-r1')
    stages.sort(key=lambda s: s['transaction_id'])
    y = [s['in_cloud'] for s in stages]
    peak = max(range(len(y)), key=lambda i: y[i])
    fig, ax = plt.subplots(figsize=(7.2, 3.1), constrained_layout=True)
    ax.plot(range(len(y)), y, color=BLUE, linewidth=1.2)
    ax.scatter([peak], [y[peak]], color=ORANGE, zorder=3, s=70,
               edgecolor=SURFACE, linewidth=2)
    ax.annotate('one cold start pays ~7.0 s for its first write,\n'
                'then the single shard drains the backlog over ~13 batches',
                (peak, y[peak]), textcoords='offset points', xytext=(22, -6),
                color=INK, fontsize=8.5, va='top')
    ax.set(xlabel='Record, in send order', ylabel='In-cloud latency (s)', ylim=(0, 9.6))
    ax.set_title('E1 at 10 records/s: the tail is one cold start, not noise')
    tidy(ax)
    fig.savefig(OUT / 'fig4_cold_start_backlog.png', bbox_inches='tight')
    plt.close(fig)

def fig_architecture():
    fig, ax = plt.subplots(figsize=(9.5, 3.2), constrained_layout=True)
    ax.set(xlim=(-2, 102), ylim=(0, 36)); ax.axis('off')
    width = 17.0
    boxes = [(0, 'replay.py\nproducer', 'held-out ULB\ntest set', AQUA),
             (20.75, 'Kinesis\nData Stream', '1 shard, 24 h\nTRIM_HORIZON', BLUE),
             (41.5, 'Lambda\ninference', 'python3.12, 128 MB\nbatch 10, window 0', BLUE),
             (62.25, 'DynamoDB\nresults', 'on-demand,\nkey transaction_id', BLUE),
             (83, 'Streamlit\ndashboard', 'local, read-only\nscan + alerts', AQUA)]
    for x, title, detail, color in boxes:
        ax.add_patch(FancyBboxPatch((x, 13), width, 11.5,
                                    boxstyle='round,pad=0.3,rounding_size=1.2',
                                    facecolor=SURFACE, edgecolor=color, linewidth=2))
        ax.text(x + width / 2, 21, title, ha='center', va='center',
                fontsize=9, color=INK, weight='bold')
        ax.text(x + width / 2, 16.3, detail, ha='center', va='center', fontsize=7, color=MUTED)
    for x in (0, 1, 2, 3):
        start = width + x * 20.75
        ax.add_patch(FancyArrowPatch((start + .4, 18.7), (start + 3.3, 18.7),
                                     arrowstyle='-|>', mutation_scale=12,
                                     color=MUTED, linewidth=1.5))
    ax.add_patch(FancyBboxPatch((41.5, 1), width, 8,
                                boxstyle='round,pad=0.3,rounding_size=1.2',
                                facecolor=SURFACE, edgecolor=ORANGE, linewidth=2))
    ax.text(50, 5, 'SQS failure destination', ha='center', va='center', fontsize=8, color=INK)
    ax.add_patch(FancyArrowPatch((50, 12.6), (50, 9.6), arrowstyle='-|>',
                                 mutation_scale=12, color=ORANGE, linewidth=1.5))
    ax.text(52, 11.1, 'retries exhausted', fontsize=7.5, color=ORANGE, va='center')
    ax.text(50, 31.5, 'Offline training: duplicate removal, chronological 60/20/20 split,\n'
                      'weighted LR vs RF, selection by validation AP, exported as a JSON model',
            ha='center', va='center', fontsize=7.5, color=MUTED)
    ax.add_patch(FancyArrowPatch((50, 28.3), (50, 25), arrowstyle='-|>',
                                 mutation_scale=12, color=MUTED, linewidth=1.5))
    fig.savefig(OUT / 'fig0_architecture.png', bbox_inches='tight')
    plt.close(fig)

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    fig_architecture(); fig_saturation(); fig_stages(); fig_batch(); fig_backlog()
    for path in sorted(OUT.glob('*.png')):
        print(path.relative_to(ROOT), path.stat().st_size, 'bytes')
