"""Bound temporary string allocations without changing district-code rules."""


def district_codes(series, patches, *, ten_digits=False, chunk_size=250000):
    import numpy as np
    import pandas as pd

    if chunk_size < 1:
        raise ValueError('chunk_size must be positive')
    output = np.empty(len(series), dtype=object)
    for start in range(0, len(series), chunk_size):
        text = series.iloc[start:start + chunk_size].astype(str)
        unique = pd.Series(text.unique(), dtype=object)
        normalized = unique.str.replace(' ', '', regex=False).str.strip().str.split('.', expand=True)[0]
        normalized = normalized.replace(patches)
        if ten_digits:
            normalized = normalized.where(normalized.str.len() != 8, normalized + '00').replace(patches)
        lookup = dict(zip(unique, normalized))
        output[start:start + len(text)] = text.map(lookup).to_numpy(copy=False)
    return pd.Series(output, index=series.index, name=0)


def map_strings(series, operation, chunk_size=250000):
    import numpy as np
    import pandas as pd
    output = np.empty(len(series), dtype=object)
    name = series.name
    for start in range(0, len(series), chunk_size):
        text = series.iloc[start:start + chunk_size].astype(str)
        unique = pd.Series(text.unique(), name=series.name, dtype=object)
        transformed = operation(unique)
        name = transformed.name
        output[start:start + len(text)] = text.map(dict(zip(unique, transformed))).to_numpy(copy=False)
    return pd.Series(output, index=series.index, name=name)


def map_values(series, operation, chunk_size=250000):
    import numpy as np
    import pandas as pd
    output = np.empty(len(series), dtype=object)
    for start in range(0, len(series), chunk_size):
        part = series.iloc[start:start + chunk_size]
        unique = pd.Series(part.unique(), dtype=object)
        output[start:start + len(part)] = part.map(dict(zip(unique, unique.apply(operation)))).to_numpy(copy=False)
    return pd.Series(output, index=series.index, name=series.name)
