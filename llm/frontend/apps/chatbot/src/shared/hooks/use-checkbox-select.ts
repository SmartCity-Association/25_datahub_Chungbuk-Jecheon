import React, { useCallback, useState } from 'react';

/**
 *
 * @param items 데이터 리스트(T[])
 * @param key 체크할 데이터의 키(keyof T)
 */
export const useCheckboxSelect = <T, K extends keyof T>(items?: T[], key?: K) => {
  const [selectedIds, setSelectedIds] = useState<T[K][]>([]);

  const handleCheckboxAll = () => {
    setSelectedIds((prev) => {
      if (prev?.length === items?.length) {
        return [];
      }

      if (key) {
        return items?.map((item) => item[key]) || [];
      }

      return [];
    });
  };

  const handleCheckbox = (e?: React.MouseEvent<HTMLElement>, itemKey?: T[K]) => {
    e?.stopPropagation();

    if (!itemKey) {
      return;
    }

    setSelectedIds((prev) => {
      if (prev.some((id) => id === itemKey)) {
        return prev.filter((id) => id !== itemKey);
      }
      return [...prev, itemKey];
    });
  };

  const reset = useCallback(() => {
    setSelectedIds([]);
  }, []);

  return { selectedIds, handleCheckboxAll, handleCheckbox, reset };
};
