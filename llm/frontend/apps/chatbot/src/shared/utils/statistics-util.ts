export const calculateDeltaRate = (currentValue: number, previousValue: number): number => {
  if (previousValue === 0) {
    return currentValue === previousValue ? 0 : 1;
  }

  return (currentValue - previousValue) / previousValue;
};

export const formatDeltaPercentage = (deltaRate: number): string => {
  return `${deltaRate > 0 ? '+' : ''}${(deltaRate * 100).toFixed(1)}%`;
};
