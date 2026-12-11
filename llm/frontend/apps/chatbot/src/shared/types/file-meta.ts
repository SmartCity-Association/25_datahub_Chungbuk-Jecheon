export type FileMeta = {
  file_name: string;
  file_path?: string;
  file_size: number;
  file_extension: string;
  file_type: string;
  only_file_name: string;
  original_file_name: string;
  is_upload?: boolean;
  file_hash?: string;

  error_code?: string;
};
