"""Share repeated Python strings without changing dtypes, nulls or row order."""
import numpy as np
import pandas as pd


def compact_strings(frame):
    for column in frame:
        values = frame[column]
        if (values.dtype == object or isinstance(values.dtype, pd.StringDtype)) and pd.api.types.infer_dtype(values, skipna=True) == 'string':
            codes, unique = pd.factorize(values, sort=False)
            if len(unique) == 0:
                continue
            missing = codes < 0
            shared = unique.to_numpy(dtype=object)[np.maximum(codes, 0)]
            if missing.any():
                shared[missing] = values.to_numpy(dtype=object)[missing]
            frame[column] = pd.Series(shared, index=values.index, name=values.name, dtype=values.dtype)
    return frame
