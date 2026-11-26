from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from esda.moran import Moran, Moran_Local
from libpysal.weights import lat2W, w_subset


@dataclass(frozen=True)
class Metrics:
    global_moran: float
    lisa_stdev: float
    evaluation_dir: Path | None = None

    def as_dict(self) -> dict[str, float]:
        return {
            "global_moran": self.global_moran,
            "lisa_stdev": self.lisa_stdev,
        }


def evaluate_raster(path: Path, permutations: int = 0) -> Metrics:
    """Calculate the two optimization objectives from a CAFlood raster."""
    with rasterio.open(path) as source:
        values = source.read(1).astype(float)
        nodata = source.nodata

    valid = np.isfinite(values)
    if nodata is not None:
        valid &= values != nodata

    flattened = values.ravel()
    valid_ids = np.flatnonzero(valid.ravel()).tolist()
    flattened = flattened[valid.ravel()]
    if flattened.size < 4:
        raise ValueError(f"Raster {path} has too few valid cells for spatial metrics")

    weights = lat2W(values.shape[0], values.shape[1], rook=True)
    #weights = lat2W(values.shape[0], values.shape[1], rook=False) #matriz de pesos espaciais Queen; Considera as 8 células adjacentes que compartilham arestas e vértices (incluindo as diagonais).
    weights = w_subset(weights, valid_ids)
    moran = Moran(flattened, weights)
    lisa = Moran_Local(
        flattened,
        weights,
        permutations=permutations,
        n_jobs=1,
        island_weight=0, # Atribui peso 0 para o vizinho "fictício" da ilha, evitando NaN
    )
    return Metrics(
        global_moran=float(moran.I),
        # Legacy Docker metric, kept here for possible reuse:
        lisa_stdev=float(np.std(lisa.Is, ddof=0)),
        # lisa_stdev=float(lisa.seI_sim.mean()),
        evaluation_dir=None,
    )
