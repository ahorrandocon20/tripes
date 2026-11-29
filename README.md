# tripes

Encuentra la combinación más barata de **tren (Renfe) + vuelo** para ir de una ciudad española a otra.

Si sales de Alicante hacia Tenerife y el vuelo más barato sale de Santiago de Compostela, tripes comprueba el tren Alicante→Santiago, le suma el traslado estación→aeropuerto y el vuelo, y compara el total contra el vuelo directo desde Alicante.

## Cómo funciona

1. Resuelve origen y destino a aeropuertos con `src/tripes/data/airports_es.csv` (una ciudad puede tener varios: Tenerife = TFN + TFS).
2. Toma como alternativos todos los aeropuertos con estación de tren, sin límite de distancia, en los **dos** extremos: salidas (patrón tren→vuelo) y llegadas (patrón vuelo→tren).
3. Pide los vuelos a Google Flights con [fli](https://github.com/punitarani/fli) en llamadas multi-origen/multi-destino: `[origen + salidas] → destino` y `origen → [llegadas]`. Sus resultados deciden qué trenes merece buscar.
4. Busca el tren directo y, de la ciudad con el vuelo más barato a la más cara, sus trenes con [renfe-cli](https://github.com/luisgonzaleznf/renfe-cli) (1 búsqueda/s por máquina, caché 6 h). Si solo el vuelo de una ciudad ya cuesta más que la última opción del top, su tren no se consulta: no podría entrar. En el patrón vuelo→tren, si ningún tren del día encaja, prueba la mañana siguiente.
5. Casa trenes y vuelos con un colchón (`--margin`, default 150 min) + traslado estación⇄aeropuerto, ordena por precio total y muestra lo más barato.

## Instalación

```sh
# renfe-cli (herramienta externa: CLI JSON de Renfe, sin cuenta ni API key)
uv tool install git+https://github.com/luisgonzaleznf/renfe-cli

# tripes
cd tripes
uv sync
uv run tripes --help
```

## Uso

```sh
uv run tripes Alicante Tenerife --date 2026-12-21
uv run tripes Alicante Tenerife -d 2026-12-21 --format json
uv run tripes Alicante Tenerife -d 2026-12-30 --return 2027-01-04 --top 5
uv run tripes Alicante Tenerife -d 2026-12-21 --links
uv run tripes Alicante Tenerife -d 2026-12-30 --return 2027-01-04 --open 1
```

El progreso va a stderr y el resultado a stdout, así que puedes encadenar `| jq`.
La salida en texto va con recuadros (rich): un panel por opción, el más barato con borde verde.
`--format json` incluye horarios completos, precios exactos y enlaces de compra (Renfe y Google Flights).

## Supuestos y límites (v1)

- Una pata por ejecución, o ida y vuelta con `--return`: las dos patas se buscan por separado (sin acoplar compañía ni aeropuertos) y se muestran ordenadas por total del viaje. 1 adulto, fechas fijas, vuelos nacionales. El patrón tren→vuelo exige trenes del mismo día; el patrón vuelo→tren tolera llegar a casa la mañana siguiente (espera máxima de 24 h).
- La tarifa del tren es la más barata que devuelve renfe-cli (Básico).
- El traslado estación→aeropuerto es una constante por aeropuerto (minutos + €) del CSV, no un dato en vivo.
- La combinación es **self-transfer**: si el tren se retrasa más que el colchón, pierdes el vuelo. El colchón es tu seguro; ajústalo con `--margin`.
- fli es ingeniería inversa de Google Flights y su versión publicada en PyPI (0.9.0) está rota: se ancla al commit `af5d0ed` de `main`. Si Google bloquea tu IP, el tramo aéreo falla con un error claro; reintenta más tarde o desde otra red.
- Sin autobuses (Alsa) por ahora.

## Aviso

Proyecto no oficial y de uso personal: sin afiliación, respaldo ni soporte de Renfe, Google ni ninguna aerolínea. Renfe y Google Flights son marcas de sus respectivos propietarios; este proyecto usa los nombres solo para indicar con qué servicios funciona. Los precios mostrados son los que los proveedores publicaban en el momento de la búsqueda: confirma el precio, el equipaje y las condiciones en la web de cada proveedor antes de comprar. Cada billete se compra por separado (self-transfer): ninguna compañía protege el enlace entre tramos.

## Desarrollo

```sh
uv run pytest -q
uvx ruff check .
```

## Roadmap

- [ ] Alsa (autobús) como segundo proveedor terrestre
- [ ] Avisar con el retraso en vivo del tren (`renfe delays`) el día del viaje
- [ ] Fechas flexibles: barrido de idas/vueltas en un rango (`fli search_dates`)
- [ ] Traslados reales estación→aeropuerto en vez de constantes
- [ ] Comparar la opción «solo tren» cuando el tren ya llega al destino
