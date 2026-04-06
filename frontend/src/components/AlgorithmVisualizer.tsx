import React, { useMemo } from 'react';
import PlotlyPlot from 'react-plotly.js';
import { generateLinearData, generateClassificationData, generateClusterData } from '../utils/dataGenerators';

const Plot = (PlotlyPlot as any).default || PlotlyPlot;

interface VisualizerProps {
  algorithm: string;
}

export const AlgorithmVisualizer: React.FC<VisualizerProps> = ({ algorithm }) => {
  const themeAccent = '#38bdf8';
  const themeMuted = '#94a3b8';

  const plotConfigLayout = {
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: { color: themeMuted, family: 'Inter' },
    margin: { t: 10, r: 10, l: 30, b: 30 },
    xaxis: { showgrid: false, zeroline: false },
    yaxis: { showgrid: false, zeroline: false },
    autosize: true
  };

  const chartData = useMemo(() => {
    switch (algorithm) {
      case 'Linear Regression': {
        const { x, y } = generateLinearData();
        return [
          {
            x: x,
            y: y,
            mode: 'markers',
            type: 'scatter',
            name: 'Data Points',
            marker: { color: themeMuted }
          },
          {
            x: [0, 10],
            y: [1, 21],
            mode: 'lines',
            type: 'scatter',
            name: 'Regression Line',
            line: { color: themeAccent, width: 3 }
          }
        ];
      }
      
      case 'Logistic Regression':
      case 'Decision Tree':
      case 'Support Vector Machine':
      case 'Random Forest': {
        const { class1, class2 } = generateClassificationData();
        return [
          {
            x: class1.x, y: class1.y,
            mode: 'markers', type: 'scatter', name: 'Class 0',
            marker: { color: themeMuted, size: 8 }
          },
          {
            x: class2.x, y: class2.y,
            mode: 'markers', type: 'scatter', name: 'Class 1',
            marker: { color: themeAccent, size: 8 }
          }
        ];
      }

      case 'K-Means Clustering': {
        const { cluster1, cluster2, cluster3 } = generateClusterData();
        return [
          { x: cluster1.x, y: cluster1.y, mode: 'markers', type: 'scatter', name: 'Cluster 1', marker: { color: '#0ea5e9', size: 8 } },
          { x: cluster2.x, y: cluster2.y, mode: 'markers', type: 'scatter', name: 'Cluster 2', marker: { color: '#f59e0b', size: 8 } },
          { x: cluster3.x, y: cluster3.y, mode: 'markers', type: 'scatter', name: 'Cluster 3', marker: { color: '#10b981', size: 8 } }
        ];
      }

      default:
        return [];
    }
  }, [algorithm]);

  return (
    <div style={{ width: '100%', height: '300px', marginBottom: '24px', position: 'relative', zIndex: 1, borderRadius: '12px', background: 'rgba(128,128,128,0.05)', border: '1px solid var(--border)' }}>
      <Plot
        // @ts-ignore
        data={chartData}
        layout={plotConfigLayout}
        useResizeHandler={true}
        style={{ width: '100%', height: '100%' }}
        config={{ displayModeBar: false }}
      />
    </div>
  );
};
