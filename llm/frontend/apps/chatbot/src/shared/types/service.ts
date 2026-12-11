export type ServiceResult<T, E = string> =
  | {
      success: true;
      data: T;
    }
  | {
      success: false;
      error?: E;
    };

export type ServiceError = {
  status: number;
  message?: string;
};
