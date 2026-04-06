export const generateLinearData = () => {
  const x = Array.from({ length: 50 }, (_, i) => i * 0.2);
  const y = x.map((val) => 2 * val + 1 + (Math.random() - 0.5) * 3);
  return { x, y };
};

export const generateClassificationData = () => {
  const x1 = Array.from({ length: 50 }, () => Math.random() * 4 + 1);
  const y1 = Array.from({ length: 50 }, () => Math.random() * 4 + 1);
  const x2 = Array.from({ length: 50 }, () => Math.random() * 4 + 6);
  const y2 = Array.from({ length: 50 }, () => Math.random() * 4 + 6);
  return { class1: { x: x1, y: y1 }, class2: { x: x2, y: y2 } };
};

export const generateClusterData = () => {
  const generateCluster = (cx: number, cy: number, spread: number) => {
    return {
      x: Array.from({ length: 40 }, () => cx + (Math.random() - 0.5) * spread),
      y: Array.from({ length: 40 }, () => cy + (Math.random() - 0.5) * spread)
    };
  };
  return {
    cluster1: generateCluster(2, 2, 3),
    cluster2: generateCluster(7, 8, 3),
    cluster3: generateCluster(8, 2, 3)
  };
};
