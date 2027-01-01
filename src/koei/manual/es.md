# Manual de Koei

Koei es un reproductor de escritorio para suscriptores de Apple Music en Linux.
De la reproducción se encarga el reproductor web oficial de Apple Music, que
funciona en una página oculta: inicias sesión en la web de Apple, y Koei nunca ve
ni guarda tu contraseña.

Koei es un proyecto independiente. No está afiliado a Apple Inc. ni autorizado o
respaldado por ella. Necesitas tu propia suscripción a Apple Music.

## Primeros pasos

1. Abre Koei desde el menú de aplicaciones o con la orden `koei`.
2. Pulsa **Iniciar sesión** e inicia sesión en la página que se abre. Después se
   cierra sola. No admite claves de acceso (*passkeys*), así que Apple te pide la
   contraseña.
3. Elige una sección en la barra lateral o busca algo.
4. Haz doble clic en una canción. Se añade a la cola y, si estaba vacía, empieza
   a sonar.

Sin iniciar sesión puedes buscar, pero solo suenan avances de las canciones.

Para cerrar la sesión, pulsa **Web de Apple** y hazlo allí.

## La ventana

- Arriba están el campo de búsqueda y sus opciones.
- A la izquierda está la barra lateral, con **Artistas**, **Álbumes**,
  **Canciones** y **Listas** de tu biblioteca, **Historial**, **Añadido
  recientemente**, **Listas de éxitos**, **Cola** y **Colas guardadas**.
- En el centro está la lista de la sección o de la búsqueda. Haz doble clic en un
  artista, un álbum o una lista para ver lo que tiene. El botón con una flecha
  vuelve a la lista anterior, en el mismo sitio en el que estabas.
- A la derecha está el panel de la canción.

La canción que suena tiene en las listas la marca ▶ y un color propio, distinto del
de la selección.

En la barra lateral también puedes usar las flechas del teclado. La sección se abre
cuando te detienes en ella, o enseguida con Intro.

Arrastra la barra de progreso, o pulsa en ella, para ir a otro momento de la canción.
Mientras la arrastras, el tiempo indica adónde vas. La rueda del ratón y las flechas
del teclado también la mueven.

## Explorar

Un artista tiene varias pestañas: **Álbumes**, también con sus sencillos, primero los
más recientes, **Canciones populares** y **Artistas similares**. Si tiene más de 300
álbumes, primero van los más populares, y los demás se cargan al bajar por la lista. Los
artistas de tu biblioteca tienen además lo que guardas de ellos, en
**En mi biblioteca**.

**Listas de éxitos** tiene las canciones, los álbumes y las listas que más suenan en tu
país. En **Por país** y **Por ciudad** están las listas con lo que más suena en otros
sitios.

En las secciones de tu biblioteca, la lista que hay junto al título elige el orden, y
Koei recuerda el de cada sección. La letra E después de un título indica que la canción
o el álbum tiene contenido explícito.

El botón con la flecha redonda vuelve a cargar la lista, igual que F5, por ejemplo para
ver lo que has cambiado en otro dispositivo. Si una lista no se puede cargar,
**Reintentar** la pide otra vez.

Selecciona varias canciones, álbumes, artistas o listas con Ctrl o Mayús, o toda la
lista con Ctrl+A. El menú del clic derecho sirve entonces para todos ellos, e Intro
añade a la cola las canciones seleccionadas.

## Buscar

Las listas que hay junto al campo de búsqueda eligen dónde buscar, en el catálogo de
Apple Music o en **Mi biblioteca**, y qué buscar. Al principio es **Todo**, y cambia al
abrir **Artistas**, **Álbumes**, **Canciones** o **Listas** en la barra lateral.

| Tipo | Qué encuentra |
|---|---|
| **Todo** | Los cinco mejores resultados de cada tipo, debajo de su nombre. **Ver todo**, a su lado, muestra los demás. |
| **Canciones** | Las que tienen todas las palabras en el título, el artista o el compositor, como en `radiohead creep` |
| **Álbumes** | Los que tienen todas las palabras en el título. Puedes añadir el artista, pero el artista solo no encuentra todos sus álbumes. |
| **Artista del álbum** | Los álbumes de un artista, primero los más recientes, o los 300 más populares si tiene más. Después, los de otros artistas con las mismas palabras en el nombre. |
| **Artistas**, **Listas** | Lo que encuentra Apple Music |

No importan las mayúsculas, los acentos ni los signos, y tampoco las palabras como
«y», «and» o «feat.»: `guns and roses` encuentra Guns N’ Roses, y `acdc` encuentra
AC/DC. Si nada tiene todas las palabras, por ejemplo porque una está mal escrita, la
lista muestra lo que encuentra Apple Music, y te avisa.

Mientras escribes, Apple Music te sugiere búsquedas, para lo que recibe lo que vas
escribiendo. Elige una con el ratón, o con las flechas e Intro. Para **Mi biblioteca**
no hay sugerencias.

Para buscar en **Mi biblioteca** tienes que haber iniciado sesión. La flecha del campo
de búsqueda muestra las búsquedas anteriores, y el botón que hay al lado las borra.

## Filtrar

Escribe en **Filtrar…**, debajo de cualquier lista, para ver solo lo que tiene ese
texto en el título, el artista o el álbum. No importan los acentos. Esc borra el
filtro, y también se borra al ir a otra lista; **Volver** lo recupera.

El botón con la letra A es **Distinguir mayúsculas y minúsculas**, y la lista que
hay al lado elige cómo se entiende el texto:

- **Texto sin formato**: tal como está escrito.
- **Patrón glob**: `*` es cualquier texto, `?` cualquier carácter y `[abc]` uno de
  esos. Con ellos, el patrón es para todo el título, artista o álbum: `love*`
  encuentra los que empiezan por «love». Sin ellos, es igual que el texto sin formato.
- **Expresión regular**: con la sintaxis de Python.

Las listas largas se cargan por partes, así que encontrarlo todo en una biblioteca
grande puede tardar un poco. En los resultados de una búsqueda, el filtro mira los
500 primeros; baja por la lista para cargar más.

En **Cola**, las canciones ocultas siguen sonando. Las acciones de las canciones solo
afectan a las que se ven, pero las de los álbumes y **Vaciar la cola** afectan también
a las ocultas. En **Colas guardadas**, el filtro es para los nombres de las colas y de
las carpetas, y una carpeta que coincide muestra todo lo que tiene.

## Cola

### Añadir música

Haz doble clic en una canción para añadirla al final de la cola. Para añadir un
álbum, una lista o un artista, o para elegir el sitio, haz clic derecho en él o
usa el menú **Cola**:

- **Reproducir ahora** lo pone justo después de la canción actual y lo reproduce
  enseguida. Después sigue el resto de la cola.
- **Reemplazar la cola** lo reproduce en lugar de la cola, cuyas canciones se quitan.
- **Añadir a la cola** lo pone al final.
- **Reproducir a continuación** lo pone justo después de la canción actual.

Un artista añade todos sus álbumes y sencillos, o los 300 más populares si tiene
más, y todas las opciones te dejan elegir si va primero lo más antiguo o lo más
reciente.

### Cambiar la cola

Abre **Cola** en la barra lateral. Haz doble clic en una canción para que suene.

- Arrastra las canciones para moverlas, o usa el menú del clic derecho o el menú
  **Cola**.
- Selecciona varias canciones con Ctrl o Mayús.
- Las acciones de los álbumes mueven o quitan todas las canciones del álbum que
  estén seguidas.
- **Vaciar la cola** lo quita todo.
- **Deshacer**, en el menú **Cola**, recupera la cola como estaba antes del último
  cambio, también si la has vaciado o reemplazado, y **Rehacer** vuelve a hacer el
  cambio. Koei recuerda los 50 últimos cambios hasta que lo cierras.

Cada canción muestra su artista, su álbum con el año, su pista y, si el álbum
tiene varios, su disco. Encima de la lista están el número de canciones y su
duración total.

Cuando empieza otra canción, la lista se mueve para mostrarla si no está a la vista.

### Guardar colas

**Guardar la cola…**, encima de la lista de la cola y en el menú **Cola**, conserva
las canciones de la cola con un nombre, en una carpeta si quieres. Con el nombre de
otra cola de esa carpeta, pregunta si quieres reemplazarla.

Están en **Colas guardadas**, en la barra lateral. Haz doble clic en una para ver
sus canciones. Estas acciones están en los botones y en el menú del clic derecho:

- **Reemplazar la cola** reproduce la cola guardada en lugar de la actual, cuyas
  canciones se quitan.
- **Añadir a la cola** pone sus canciones al final.
- **Carpeta nueva…** crea una carpeta, dentro de la seleccionada si la hay.
- **Cambiar el nombre…** y **Borrar** sirven para colas y carpetas. Al borrar una
  carpeta se borra también lo que tiene.
- **Mover a la carpeta** cambia la carpeta. También puedes arrastrar las colas y las
  carpetas.

### La próxima vez

Al cerrarse, Koei guarda la cola, y la próxima vez abre **Cola** y sigue desde el
mismo punto. Si
la música estaba en pausa, espera a que pulses reproducir. Puedes cambiarlo en
las preferencias.

Si tu sesión de Apple Music ha caducado, **Cola** te pide que la inicies, y entonces
vuelven tus canciones. Si no se pueden cargar algunas, te dice cuántas son. No se
pierden: Koei guarda su sitio y vuelve a intentarlo la próxima vez.

## Favoritos, biblioteca y listas

Haz clic derecho en una canción, un álbum o un artista, o en la carátula o el título de
la canción que suena. Lo que puedes hacer está también en el menú **Selección**, para lo
que esté seleccionado en la lista:

- **Ir al álbum** e **Ir al artista** los abren. **Volver** regresa a donde estabas.
- **Añadir a favoritos** y **Quitar de favoritos** hacen lo mismo que la estrella de la
  canción actual. Apple Music pone tus canciones favoritas en una lista de tu
  biblioteca.
- **Añadir a la biblioteca** guarda en ella algo del catálogo de Apple Music. Puede
  tardar un poco en aparecer en su sección; pulsa F5 para volver a cargarla.
- **Añadir a una lista…** pone las canciones al final de una de tus listas, o de una
  nueva. Un álbum, un artista u otra lista añaden las mismas que a la cola.

Para las tres últimas tienes que haber iniciado sesión. Cambian tu cuenta de Apple
Music, así que lo verás también en tus otros dispositivos. Koei no quita nada de tu
biblioteca ni de tus listas: para eso, pulsa **Web de Apple**.

## Panel de la canción

El panel tiene dos pestañas:

- **Detalles**: la carátula, el progreso, el volumen, los controles y los datos
  de la canción. Selecciona un texto y abre su menú con el botón derecho:
  **Buscar** lo busca en el navegador, con el buscador que elijas.
- **Letra**: la letra de la canción.

Ocúltalo o muéstralo con F9 o con el botón que hay junto a las pestañas. Cuando
sus controles no están a la vista, aparece una barra con ellos en la parte de
abajo.

Pulsa en el altavoz para silenciar la música, y otra vez para recuperar el volumen. La
próxima vez que abras Koei habrá sonido.

## Temporizador de apagado

**Reproducción > Temporizador de apagado** pausa la música después de los minutos que
elijas, o **Al final de la canción**. El tiempo que queda está en la parte de abajo de
la ventana; púlsalo para elegir otro, o **Desactivado**. Solo se para la música: no se
apagan ni Koei ni el ordenador.

## Letras

Koei pide las letras a Apple Music, para lo que tienes que haber iniciado sesión. Si
no las tiene, las busca en [LRCLIB](https://lrclib.net) y
[NetEase](https://music.163.com), que reciben el título y el artista de la canción.
Lo hace mientras el panel está visible. Para evitarlo, desactiva **Buscar letras en
Internet** en las preferencias, con lo que tampoco se piden a Apple Music.

Las letras encontradas se guardan en una caché, así que no se buscan otra vez ni
necesitan Internet. Junto a su origen se indica cuándo vienen de ella. Las de LRCLIB
y NetEase se sustituyen si Apple Music tiene la letra, salvo que sigan la canción y
las de Apple Music no.

Las letras con tiempos siguen la canción. Pulsa en una línea para ir a ese
momento. Si las desplazas, dejan de seguir la canción durante 5 segundos.

- **Idioma** muestra la letra en tu idioma, y al pulsarlo otra vez vuelve la
  original. La traducción la hace Google, que recibe la letra; no se envía nada
  hasta que lo activas, y entonces se traduce cada canción hasta que lo desactives.
  El idioma es el de Koei, salvo que elijas otro en las preferencias. Cada
  traducción se guarda, así que solo se pide una vez.
- **Romanizar**, en la lista de ese botón, muestra el japonés y el coreano con el alfabeto latino. Muchos
  caracteres japoneses tienen varias lecturas, así que puede haber errores.
- **Buscar…** encuentra una canción que tiene otro nombre en esos servicios. La
  que elijas se recuerda para esa canción hasta que pulses **Olvidar elección**.
  Su letra se descarga y reemplaza a la que tenía la canción, después de preguntarte.
- **Restaurar la letra anterior**, en la lista de ese botón, vuelve a la que se
  reemplazó. Si la eliges otra vez, vuelve la nueva.
- **Editar**, en la lista de ese botón, cambia la letra y la guarda para ese
  título, artista y álbum. Las líneas pueden empezar con su tiempo, como
  `[01:23.45]`. Borra todo el texto para volver a la letra de los servicios.
  **Cancelar** te pregunta antes de descartar lo que has cambiado. Sin la búsqueda
  de letras en Internet, el botón es este.

## Historial

**Historial**, en la barra lateral, tiene las últimas canciones que has tocado.
El menú **Historial** borra las canciones y las búsquedas, después de preguntarte.

## Bandeja del sistema

Minimiza la ventana para ocultarla en la bandeja del sistema; la música sigue
sonando. Haz clic en el icono para mostrar u ocultar la ventana, o clic derecho
para ver los controles.

Al cerrar la ventana se cierra Koei, salvo que elijas en las preferencias que
siga en la bandeja. En ese caso, sal desde el menú del icono o con Ctrl+Q.

En Wayland, minimizar a la bandeja necesita KDE Plasma y dbus-python. Si no hay
bandeja del sistema, la ventana se minimiza y se cierra como siempre.

## Preferencias

Ábrelas con **Preferencias > Configurar Koei…**

| Opción | Qué hace |
|---|---|
| **Canciones tocadas que se recuerdan:** | Tamaño del historial. Con **Ninguna** no se guarda nada. |
| **Búsquedas que se recuerdan:** | Lo mismo para las búsquedas |
| **Buscar letras en Internet** | Usa los servicios de letras |
| **Traducir las letras a:** | Idioma de las traducciones |
| **Guardar la cola al cerrar** | Si está desactivada, Koei empieza con la cola vacía |
| **Continuar donde lo dejaste** | Si está desactivada, la cola vuelve, pero la música no empieza sola |
| **Seguir en la bandeja del sistema al cerrar la ventana** | Cerrar la ventana la oculta en vez de salir |
| **Espacio en disco del reproductor web:** | Máximo que ocupa lo que descarga, sobre todo canciones, de unos 8 MB cada una. Cuando se llena, se borra lo más antiguo. Se aplica la próxima vez que abras Koei. |

## Idioma

Koei está en inglés, español y gallego, y usa el idioma de tu escritorio. Para
usar otro, ábrelo con la variable `LANGUAGE`, por ejemplo `LANGUAGE=gl koei`.

## Atajos de teclado

| Teclas | Acción |
|---|---|
| Ctrl+Espacio | Reproducir o pausar |
| Ctrl+Izquierda, Ctrl+Derecha | Canción anterior o siguiente |
| Ctrl+Mayús+Izquierda, Ctrl+Mayús+Derecha | Retroceder o avanzar 5 segundos en la canción |
| Izquierda, Derecha | Lo mismo, en la barra de progreso |
| Av Pág, Re Pág | En la barra de progreso, retroceder o avanzar 30 segundos |
| Ctrl+Arriba, Ctrl+Abajo | Subir o bajar el volumen |
| Ctrl+M | Silenciar, o recuperar el sonido |
| Ctrl+F | Buscar |
| Alt+Izquierda | Volver atrás |
| F5 | Volver a cargar la lista |
| Ctrl+A | Seleccionar toda la lista |
| F9 | Mostrar u ocultar el panel de la canción |
| Alt+Arriba, Alt+Abajo | Mover las canciones seleccionadas de la cola |
| Alt+Mayús+Arriba, Alt+Mayús+Abajo | Mover el álbum en la cola |
| Ctrl+S | Guardar la cola, o la letra que estás editando |
| F2, Supr | Cambiar el nombre de la cola guardada o carpeta seleccionada, o borrarla |
| Ctrl+Mayús+A | Seleccionar el álbum en la cola |
| Supr, Mayús+Supr | Quitar de la cola las canciones seleccionadas, o el álbum |
| Ctrl+Z, Ctrl+Mayús+Z | Deshacer o rehacer el último cambio de la cola |
| F1 | Abrir este manual |
| Ctrl+Q | Salir |

Las teclas multimedia, los elementos gráficos del escritorio y `playerctl`
también controlan Koei, mediante MPRIS. Hace falta dbus-python. MPRIS también les da la
letra de la canción, con sus tiempos si los tiene; las nuevas solo se buscan mientras
el panel está visible.

## Opciones de la línea de órdenes

| Opción | Descripción |
|---|---|
| `--widevine-path RUTA` | Ruta de `libwidevinecdm.so`, si no se encuentra |
| `--url URL` | Dirección del reproductor web |
| `--user-agent TEXTO` | Identificación del navegador que se envía a la web |
| `--debug` | Muestra los mensajes y las peticiones del reproductor web |

## Solución de problemas

- *Dice que falta el módulo DRM Widevine*: instala Google Chrome, o reproduce
  algo protegido en Firefox, o indica la ruta con `--widevine-path`.
- *Dice que falta el códec AAC*: tu QtWebEngine se compiló sin códecs
  propietarios. Busca otro paquete en tu distribución y comprueba que no estés
  usando el PySide6 de PyPI.
- *Solo suenan 30 segundos de cada canción*: no has iniciado sesión o la cuenta
  no tiene suscripción.
- *Dice que no se puede conectar con Apple Music*: comprueba tu conexión. No hace falta
  que cierres Koei, porque lo sigue intentando.
- *Dice que Apple Music ha recibido demasiadas peticiones*: tiene un límite, al que
  puedes llegar si añades muchos álbumes a la vez. Vuelve a funcionar a los pocos
  minutos.
- *Dice que Google ha recibido demasiadas peticiones*: su servicio tiene un límite,
  en el que cuentan también las de otros programas y dispositivos de tu red. Koei
  espera antes de volver a preguntar, y las letras ya traducidas siguen funcionando.
- *Otra cosa*: ejecuta `koei --debug`. Antes de compartir el resultado,
  comprueba que no contenga datos personales.

## Tus datos

- `~/.local/share/iserantes/koei`: la sesión web, en `web`, la cola, en `queue.json`, las
  colas guardadas, en `saved_queues.json`, y las letras y canciones que has guardado. Trátala como privada, porque mantiene tu
  sesión iniciada.
- `~/.config/iserantes/koei`: las preferencias y el historial de canciones y búsquedas.
- `~/.cache/iserantes/koei`: las carátulas, que ocupan hasta 200 MB, y lo que descarga
  el reproductor web, con el límite que elijas en las preferencias.

Borra estas carpetas para empezar de cero.
