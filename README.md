# tripes

Encuentra la combinación más barata de **tren (Renfe) o bus (Alsa) + vuelo** para ir de una ciudad española a otra.

Si sales de Alicante hacia Tenerife y el vuelo más barato sale de Santiago de Compostela, tripes comprueba el tren Alicante→Santiago, le suma el traslado estación→aeropuerto y el vuelo, y compara el total contra el vuelo directo desde Alicante.

## Cómo funciona

1. Resuelve origen y destino a aeropuertos con `src/tripes/data/airports_es.csv` (una ciudad puede tener varios: Tenerife = TFN + TFS).
2. Toma como alternativos todos los aeropuertos con estación de tren, sin límite de distancia, en los **dos** extremos: salidas (patrón tren→vuelo) y llegadas (patrón vuelo→tren).
3. Pide los vuelos al buscador público de Ryanair (su endpoint `farfnd`, sin API key): una llamada por aeropuerto de salida devuelve la tarifa más barata por destino. Sus resultados deciden qué trenes merece buscar.
4. Busca el tren y el bus directos y, de la ciudad con el vuelo más barato a la más cara, sus trenes con [renfe-cli](https://github.com/luisgonzaleznf/renfe-cli) (1 búsqueda/s por máquina) y sus buses con [alsa-cli](https://github.com/ahorrandocon20/alsa-cli), los dos a la vez y con caché de 6 h. En cada tramo gana el más barato que encaje con el vuelo. Si solo el vuelo de una ciudad ya cuesta más que la última opción del top, su tren y su bus no se consultan: no podrían entrar. Alsa se consulta por ID de estación (`src/tripes/data/alsa_stations.csv`); una ciudad sin estación ahí no tiene buses.
5. Casa trenes o buses y vuelos con un colchón (`--margin`, default 150 min) + traslado estación⇄aeropuerto, ordena por precio total y muestra lo más barato.

## Instalación

```sh
# renfe-cli (herramienta externa: CLI JSON de Renfe, sin cuenta ni API key)
uv tool install git+https://github.com/luisgonzaleznf/renfe-cli

# alsa-cli (opcional: sin él no hay buses, solo trenes)
uv tool install git+https://github.com/ahorrandocon20/alsa-cli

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
`--format json` incluye horarios completos, precios exactos y enlaces de compra (Renfe, Alsa y Ryanair).

## Web

```sh
uv run uvicorn tripes.web:app
# abre http://127.0.0.1:8000
```

La misma búsqueda del CLI en el navegador: origen, destino y fecha, y devuelve
las opciones combinadas (vuelo directo, solo tren o bus, tren o bus→vuelo,
vuelo→tren o bus y tren o bus→vuelo→tren o bus) con su total y enlaces de compra. Requiere el binario `renfe`
instalado; como Renfe se consulta a 1 búsqueda/s, una búsqueda tarda de unos
segundos a ~1 min (la caché de 6 h hace que repetirla sea instantánea).

## Supuestos y límites (v1)

- Una pata por ejecución, o ida y vuelta con `--return`: las dos patas se buscan por separado (sin acoplar compañía ni aeropuertos) y se muestran ordenadas por total del viaje. 1 adulto, fechas fijas, vuelos nacionales. Las fechas son de llegada: cada pata sale y llega al destino final ese mismo día; lo que aterriza o llega en tren pasada la medianoche se descarta.
- La tarifa del tren es la más barata que devuelve renfe-cli (Básico); la del bus, la más barata que devuelve alsa-cli. Solo Alsa: otras compañías de bus (Monbus, Avanza…) no se consultan.
- El traslado estación→aeropuerto es una constante por aeropuerto (minutos + €) del CSV, no un dato en vivo.
- La combinación es **self-transfer**: si el tren o el bus se retrasa más que el colchón, pierdes el vuelo. El colchón es tu seguro; ajústalo con `--margin`.
- Los vuelos son **solo Ryanair** (endpoint público `farfnd`, sin API key): Vueling, Iberia y Air Europa no aparecen todavía. Si Ryanair cambia su endpoint, el tramo aéreo falla con un error claro.
- Sin autobuses (Alsa) por ahora.

## Aviso

Proyecto no oficial y de uso personal: sin afiliación, respaldo ni soporte de Renfe, Alsa ni ninguna aerolínea. Renfe, Alsa y Ryanair son marcas de sus respectivos propietarios; este proyecto usa los nombres solo para indicar con qué servicios funciona. Los precios mostrados son los que los proveedores publicaban en el momento de la búsqueda: confirma el precio, el equipaje y las condiciones en la web de cada proveedor antes de comprar. Cada billete se compra por separado (self-transfer): ninguna compañía protege el enlace entre tramos.

## Desarrollo

```sh
uv run pytest -q
uvx ruff check .
```

## Roadmap

- [ ] Alsa (autobús) como segundo proveedor terrestre
- [ ] Avisar con el retraso en vivo del tren (`renfe delays`) el día del viaje
- [ ] Fechas flexibles en el CLI (la web ya tiene ±3 días)
- [ ] Traslados reales estación→aeropuerto en vez de constantes
- [ ] Comparar la opción «solo tren» cuando el tren ya llega al destino
