import { ServiceError } from '@/shared/types/service';
import type { ServiceResult } from '@/shared/types/service';

export const fromData = <T>(data: T | nil, error?: string): ServiceResult<T> => {
  return data != null ? { success: true, data } : { success: false, error };
};

export const fromPromiseSettledResult = <T>(result: PromiseSettledResult<T | nil>): ServiceResult<T> => {
  return result.status === 'fulfilled' ? fromData(result.value) : { success: false, error: result.reason };
};

export const isServiceError = (error: unknown): error is ServiceError => {
  return (
    typeof error === 'object' &&
    error !== null &&
    typeof (error as Record<string, unknown>).status === 'number'
  );
};
