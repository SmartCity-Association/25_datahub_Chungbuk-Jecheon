export type PaginationInput = {
  page?: number;
  per_page?: number;
};

export type PaginationOutput<T> = Required<PaginationInput> & {
  total_count: number;
  items: T[];
};
