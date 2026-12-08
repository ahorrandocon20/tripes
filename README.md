# tripes

Encuentra la combinación más barata de **tren (Renfe) o bus (Alsa) + vuelo (Ryanair o Vueling)** para ir de una ciudad española a otra.

Si sales de Alicante hacia Tenerife y el vuelo más barato sale de Santiago de Compostela, tripes comprueba el tren Alicante→Santiago, le suma el traslado estación→aeropuerto y el vuelo, y compara el total contra el vuelo directo desde Alicante.

https://github.com/user-attachments/assets/b65fb816-e0c7-4773-9ea6-17dde9c8a445

## Cómo funciona

1. Resuelve origen y destino a aeropuertos con `src/tripes/data/airports_es.csv` (una ciudad puede tener varios: Tenerife = TFN + TFS).
2. Toma como alternativos todos los aeropuertos con estación de tren, sin límite de distancia, en los **dos** extremos: salidas (patrón tren→vuelo) y llegadas (patrón vuelo→tren).
3. Pide los vuelos con una petición por aeropuerto de salida (farfnd devuelve la más barata a cada destino): la unión de orígenes de A (origen + salidas alternativas → destino), B (origen → llegadas alternativas) y C (alternativas → alternativas) se filtra por destino en cliente. Sus resultados deciden qué trenes merece buscar, y las tandas de trenes arrancan sin esperar a Vueling: sus vuelos solo pueden añadir ciudades y bajar suelos, nunca lo contrario.
   - **Ryanair** (su endpoint público `farfnd`, sin API key) entra en las tres: una petición por aeropuerto de salida devuelve la tarifa más barata por destino.
   - **Vueling** ([vueling-cli](https://github.com/ahorrandocon20/vueling-cli)) entra solo en A y B: todas las rutas van en una sola llamada `vueling batch` (una sesión anónima y 5 rutas a la vez), así que en C serían cientos de pares. Devuelve todos sus vuelos directos de ese día con hora real. Si Vueling falla se avisa y la búsqueda sigue con Ryanair; si falla Ryanair, la búsqueda falla.
4. Busca el tren y el bus directos y, de la ciudad con el vuelo más barato a la más cara, sus trenes con [renfe-cli](https://github.com/luisgonzaleznf/renfe-cli) y sus buses con [alsa-cli](https://github.com/ahorrandocon20/alsa-cli), en tandas de tres ciudades a la vez (renfe-cli se espacia solo a 1 búsqueda/s por máquina). Trenes, buses y vuelos tienen caché en disco de 6 h, una por proveedor y aeropuerto de salida. En cada tramo gana el más barato que encaje con el vuelo. Si solo el vuelo de una ciudad ya cuesta más que la última opción del top (`--top`, 3 por defecto), su tren y su bus no se consultan: no podrían entrar. Alsa se consulta por ID de estación (`src/tripes/data/alsa_stations.csv`); una ciudad sin estación ahí no tiene buses.
5. Casa trenes o buses y vuelos con un colchón (`--margin`, default 150 min) + traslado estación⇄aeropuerto, descarta lo que no llega al destino el día pedido, ordena por precio total y muestra lo más barato.

## Instalación

```sh
# renfe-cli (CLI JSON de Renfe, sin cuenta ni API key). De momento, el fork con los
# enlaces de compra directos a la lista de trenes, hasta que el original acepte el cambio
uv tool install git+https://github.com/ahorrandocon20/renfe-cli

# alsa-cli (opcional: sin él no hay buses, solo trenes)
uv tool install git+https://github.com/ahorrandocon20/alsa-cli

# vueling-cli (opcional: sin él los vuelos son solo Ryanair; hace falta v0.2.0+,
# el que trae `vueling batch`)
uv tool install git+https://github.com/ahorrandocon20/vueling-cli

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
`--format json` incluye horarios completos, precios exactos y enlaces de compra (Renfe, Alsa, Ryanair y Vueling).

## Web

La web es un frontend React (en `web/`) que se compila dentro del paquete y sirve FastAPI.
La primera vez hace falta Node y pnpm para compilarla:

```sh
pnpm --dir web install
pnpm --dir web build      # genera src/tripes/web/dist
uv run tripes-web         # arranca en http://127.0.0.1:8000 y abre el navegador
```

Para tocar el diseño, `uv run uvicorn tripes.web:app` en una terminal y `pnpm --dir web dev`
en otra (Vite en http://localhost:5173, que reenvía `/api` al backend).

La misma búsqueda del CLI en el navegador: origen, destino, fecha y vuelta opcional, y devuelve
las opciones combinadas (vuelo directo, solo tren o bus, tren o bus→vuelo,
vuelo→tren o bus y tren o bus→vuelo→tren o bus) con su total y enlaces de compra. Requiere el binario `renfe`
instalado (`alsa` y `vueling`, opcionales). Una búsqueda en frío tarda unos 10–20 s
(casi todo es Renfe: tres ciudades a la vez, cada búsqueda espaciada a 1/s;
Vueling corre en paralelo con las tandas); la caché de 6 h hace que repetirla
sea instantánea.

## Supuestos y límites (v1)

- Una pata por ejecución, o ida y vuelta con `--return`: las dos patas se buscan por separado (sin acoplar compañía ni aeropuertos) y se muestran ordenadas por total del viaje. 1 adulto, fechas fijas, vuelos nacionales. Las fechas son de llegada: cada pata sale y llega al destino final ese mismo día; lo que aterriza o llega en tren pasada la medianoche se descarta.
- La tarifa del tren es la más barata que devuelve renfe-cli (Básico); la del bus, la más barata que devuelve alsa-cli. Solo Alsa: otras compañías de bus (Monbus, Avanza…) no se consultan.
- El traslado estación→aeropuerto es una constante por aeropuerto (minutos + €) del CSV, no un dato en vivo.
- La combinación es **self-transfer**: si el tren o el bus se retrasa más que el colchón, pierdes el vuelo. El colchón es tu seguro; ajústalo con `--margin`.
- Los vuelos son **solo Ryanair y Vueling**, solo directos: Iberia, Air Europa, Binter y Volotea no aparecen todavía (Binter es la única a La Gomera y El Hierro). Si Ryanair cambia su endpoint, el tramo aéreo falla con un error claro.
- Vueling no entra en tren→vuelo→tren (ver paso 3).
- Los precios de los dos no son iguales de exactos: Ryanair da el «más barato del día» de `farfnd` y Vueling la tarifa reservable al buscar.
- Las horas de Ryanair se tratan como hora peninsular, también en Canarias (1 h de desfase allí); las de Vueling salen de UTC y son exactas.

## Aviso

Proyecto no oficial y de uso personal: sin afiliación, respaldo ni soporte de Renfe, Alsa ni ninguna aerolínea. Renfe, Alsa, Ryanair y Vueling son marcas de sus respectivos propietarios; este proyecto usa los nombres solo para indicar con qué servicios funciona. Los precios mostrados son los que los proveedores publicaban en el momento de la búsqueda: confirma el precio, el equipaje y las condiciones en la web de cada proveedor antes de comprar. Cada billete se compra por separado (self-transfer): ninguna compañía protege el enlace entre tramos.

## Desarrollo

```sh
uv run pytest -q
uvx ruff check .
```

## Roadmap

- [x] Alsa (autobús) como segundo proveedor terrestre
- [x] Comparar la opción «solo tren» (y «solo bus») cuando ya llega al destino
- [x] Vueling como segunda aerolínea
- [ ] Más aerolíneas: Iberia/Air Nostrum, Binter, Air Europa, Volotea
- [ ] Vueling en tren→vuelo→tren, podando pares con `vueling cheapest`
- [ ] Horas de Canarias correctas en Ryanair
- [ ] Avisar con el retraso en vivo del tren (`renfe delays`) el día del viaje
- [ ] Fechas flexibles (CLI y web)
- [ ] Traslados reales estación→aeropuerto en vez de constantes

## Créditos

- [renfe-cli](https://github.com/luisgonzaleznf/renfe-cli), de [luisgonzaleznf](https://github.com/luisgonzaleznf): todos los trenes de Renfe salen de aquí. tripes usa de momento [el fork](https://github.com/ahorrandocon20/renfe-cli) con los enlaces de compra directos a la lista de trenes, hasta que el original acepte [el cambio](https://github.com/luisgonzaleznf/renfe-cli/pull/28).
- Proyectos propios que tripes usa como proveedores: [alsa-cli](https://github.com/ahorrandocon20/alsa-cli) (buses de Alsa) y [vueling-cli](https://github.com/ahorrandocon20/vueling-cli) (vuelos de Vueling).
- [VT323](https://fonts.google.com/specimen/VT323), de Peter Hull (SIL Open Font License), servida con [Fontsource](https://fontsource.org): la tipografía pixelada de la web.
- Hecho con [FastAPI](https://fastapi.tiangolo.com), [Uvicorn](https://www.uvicorn.org), [Typer](https://typer.tiangolo.com), [Rich](https://github.com/Textualize/rich), [HTTPX](https://www.python-httpx.org), [React](https://react.dev) y [Vite](https://vite.dev).
