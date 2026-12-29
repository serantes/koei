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
  recientemente**, **Cola** y **Colas guardadas**.
- En el centro está la lista de la sección o de la búsqueda. Haz doble clic en un
  artista para ver sus álbumes y sencillos, primero los más recientes, y en un
  álbum o lista para ver sus canciones. El botón con una flecha vuelve atrás.
- A la derecha está el panel de la canción.

La canción que suena tiene en las listas la marca ▶ y un color propio, distinto del
de la selección.

## Buscar

Una búsqueda encuentra el tipo de elementos de la sección elegida en la barra
lateral. La lista que hay junto al campo de búsqueda lo cambia, y la otra elige
entre el catálogo de Apple Music y **Mi biblioteca**.

| Tipo | Qué encuentra |
|---|---|
| **Canciones** | Las que tienen todas las palabras en el título o en el artista, como en `radiohead creep` |
| **Álbumes** | Los que tienen todas las palabras en el título. Puedes añadir el artista, pero el artista solo no encuentra todos sus álbumes. |
| **Artista del álbum** | Los álbumes de un artista |
| **Artistas**, **Listas** | Lo que encuentra Apple Music |

No importan las mayúsculas ni los acentos. La flecha del campo de búsqueda
muestra las búsquedas anteriores, y el botón que hay al lado las borra.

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

- **Reemplazar la cola** lo reproduce en lugar de la cola, cuyas canciones se quitan.
- **Añadir a la cola** lo pone al final.
- **Reproducir a continuación** lo pone justo después de la canción actual.

Un artista añade todos sus álbumes y sencillos, y todas las opciones te dejan
elegir si va primero lo más antiguo o lo más reciente.

### Cambiar la cola

Abre **Cola** en la barra lateral. Haz doble clic en una canción para que suene.

- Arrastra las canciones para moverlas, o usa el menú del clic derecho o el menú
  **Cola**.
- Selecciona varias canciones con Ctrl o Mayús.
- Las acciones de los álbumes mueven o quitan todas las canciones del álbum que
  estén seguidas.
- **Vaciar la cola** lo quita todo.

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

## Panel de la canción

El panel tiene dos pestañas:

- **Detalles**: la carátula, el progreso, el volumen, los controles y los datos
  de la canción. Selecciona un texto y abre su menú con el botón derecho:
  **Buscar** lo busca en el navegador, con el buscador que elijas.
- **Letra**: la letra de la canción.

Ocúltalo o muéstralo con F9 o con el botón que hay junto a las pestañas. Cuando
sus controles no están a la vista, aparece una barra con ellos en la parte de
abajo.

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
  `[01:23.45]`. Borra todo el texto para volver a la letra de los servicios. Sin
  la búsqueda de letras en Internet, el botón es este.

## Historial

**Historial**, en la barra lateral, tiene las últimas canciones que has tocado.
El menú **Historial** borra las canciones y las búsquedas.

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

## Idioma

Koei está en inglés, español y gallego, y usa el idioma de tu escritorio. Para
usar otro, ábrelo con la variable `LANGUAGE`, por ejemplo `LANGUAGE=gl koei`.

## Atajos de teclado

| Teclas | Acción |
|---|---|
| Ctrl+Espacio | Reproducir o pausar |
| Ctrl+Izquierda, Ctrl+Derecha | Canción anterior o siguiente |
| Ctrl+F | Buscar |
| Alt+Izquierda | Volver atrás |
| F9 | Mostrar u ocultar el panel de la canción |
| Alt+Arriba, Alt+Abajo | Mover las canciones seleccionadas de la cola |
| Alt+Mayús+Arriba, Alt+Mayús+Abajo | Mover el álbum en la cola |
| Ctrl+S | Guardar la cola |
| F2, Supr | Cambiar el nombre de la cola guardada o carpeta seleccionada, o borrarla |
| Ctrl+Mayús+A | Seleccionar el álbum en la cola |
| Supr, Mayús+Supr | Quitar de la cola las canciones seleccionadas, o el álbum |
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
- `~/.cache/iserantes/koei`: las carátulas.

Borra estas carpetas para empezar de cero.
