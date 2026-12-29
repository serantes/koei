# Manual de Koei

Koei é un reprodutor de escritorio para subscritores de Apple Music en Linux. Da
reprodución encárgase o reprodutor web oficial de Apple Music, que funciona nunha
páxina oculta: inicias sesión na web de Apple, e Koei nunca ve nin garda o teu
contrasinal.

Koei é un proxecto independente. Non está afiliado a Apple Inc. nin autorizado ou
apoiado por ela. Necesitas a túa propia subscrición a Apple Music.

## Primeiros pasos

1. Abre Koei desde o menú de aplicacións ou coa orde `koei`.
2. Preme **Iniciar sesión** e inicia sesión na páxina que se abre. Despois
   péchase soa. Non admite claves de acceso (*passkeys*), así que Apple pídeche o
   contrasinal.
3. Escolle unha sección na barra lateral ou busca algo.
4. Fai dobre clic nunha canción. Engádese á cola e, se estaba baleira, comeza a
   soar.

Sen iniciar sesión podes buscar, pero só soan avances das cancións.

Para pechar a sesión, preme **Web de Apple** e faino alí.

## A xanela

- Arriba están o campo de busca e as súas opcións.
- Á esquerda está a barra lateral, con **Artistas**, **Álbums**, **Cancións** e
  **Listas** da túa biblioteca, **Historial**, **Engadido recentemente**,
  **Cola** e **Colas gardadas**.
- No centro está a lista da sección ou da busca. Fai dobre clic nun artista para
  ver os seus álbums e sinxelos, primeiro os máis recentes, e nun álbum ou lista
  para ver as súas cancións. O botón cunha frecha volve atrás.
- Á dereita está o panel da canción.

A canción que soa ten nas listas a marca ▶ e unha cor propia, distinta da da
selección.

## Buscar

Unha busca atopa o tipo de elementos da sección escollida na barra lateral. A
lista que hai xunto ao campo de busca cámbiao, e a outra escolle entre o catálogo
de Apple Music e **A miña biblioteca**.

| Tipo | Que atopa |
|---|---|
| **Cancións** | As que teñen todas as palabras no título ou no artista, como en `radiohead creep` |
| **Álbums** | Os que teñen todas as palabras no título. Podes engadir o artista, pero o artista só non atopa todos os seus álbums. |
| **Artista do álbum** | Os álbums dun artista |
| **Artistas**, **Listas** | O que atopa Apple Music |

Non importan as maiúsculas nin os acentos. A frecha do campo de busca mostra as
buscas anteriores, e o botón que hai ao lado bórraas.

## Filtrar

Escribe en **Filtrar…**, debaixo de calquera lista, para ver só o que ten ese texto
no título, no artista ou no álbum. Non importan os acentos. Esc borra o filtro, e
tamén se borra ao ir a outra lista; **Volver** recupérao.

O botón coa letra A é **Distinguir maiúsculas e minúsculas**, e a lista que hai ao
lado escolle como se entende o texto:

- **Texto simple**: tal como está escrito.
- **Patrón glob**: `*` é calquera texto, `?` calquera carácter e `[abc]` un deses.
  Con eles, o patrón é para todo o título, artista ou álbum: `love*` atopa os que
  empezan por «love». Sen eles, é igual que o texto simple.
- **Expresión regular**: coa sintaxe de Python.

As listas longas cárganse por partes, así que atopalo todo nunha biblioteca grande
pode tardar un pouco. Nos resultados dunha busca, o filtro mira os 500 primeiros;
baixa pola lista para cargar máis.

En **Cola**, as cancións ocultas seguen soando. As accións das cancións só afectan ás
que se ven, pero as dos álbums e **Baleirar a cola** afectan tamén ás ocultas. En
**Colas gardadas**, o filtro é para os nomes das colas e dos cartafoles, e un
cartafol que coincide mostra todo o que ten.

## Cola

### Engadir música

Fai dobre clic nunha canción para engadila ao final da cola. Para engadir un
álbum, unha lista ou un artista, ou para escoller o sitio, fai clic dereito nel
ou usa o menú **Cola**:

- **Substituír a cola** reprodúceo en lugar da cola, da que se quitan as cancións.
- **Engadir á cola** pono ao final.
- **Reproducir a continuación** pono xusto despois da canción actual.

Un artista engade todos os seus álbums e sinxelos, e todas as opcións déixanche
escoller se vai primeiro o máis antigo ou o máis recente.

### Cambiar a cola

Abre **Cola** na barra lateral. Fai dobre clic nunha canción para que soe.

- Arrastra as cancións para movelas, ou usa o menú do clic dereito ou o menú
  **Cola**.
- Selecciona varias cancións con Ctrl ou Maiús.
- As accións dos álbums moven ou quitan todas as cancións do álbum que estean
  seguidas.
- **Baleirar a cola** quítao todo.

Cada canción mostra o seu artista, o seu álbum co ano, a súa pista e, se o álbum
ten varios, o seu disco. Enriba da lista están o número de cancións e a súa
duración total.

Cando comeza outra canción, a lista móvese para mostrala se non está á vista.

### Gardar colas

**Gardar a cola…**, enriba da lista da cola e no menú **Cola**, conserva as
cancións da cola cun nome, nun cartafol se queres. Co nome doutra cola dese
cartafol, pregunta se queres substituíla.

Están en **Colas gardadas**, na barra lateral. Fai dobre clic nunha para ver as
súas cancións. Estas accións están nos botóns e no menú do clic dereito:

- **Substituír a cola** reproduce a cola gardada en lugar da actual, da que se
  quitan as cancións.
- **Engadir á cola** pon as súas cancións ao final.
- **Cartafol novo…** crea un cartafol, dentro do seleccionado se o hai.
- **Cambiar o nome…** e **Borrar** serven para colas e cartafoles. Ao borrar un
  cartafol bórrase tamén o que ten.
- **Mover ao cartafol** cambia o cartafol. Tamén podes arrastrar as colas e os
  cartafoles.

### A próxima vez

Ao pecharse, Koei garda a cola, e a próxima vez abre **Cola** e segue desde o
mesmo punto. Se a
música estaba en pausa, espera a que premas reproducir. Podes cambialo nas
preferencias.

## Panel da canción

O panel ten dúas lapelas:

- **Detalles**: a portada, o progreso, o volume, os controis e os datos da
  canción. Selecciona un texto e abre o seu menú co botón dereito: **Buscar**
  búscao no navegador, co buscador que elixas.
- **Letra**: a letra da canción.

Ocúltao ou móstrao con F9 ou co botón que hai xunto ás lapelas. Cando os seus
controis non están á vista, aparece unha barra con eles na parte de abaixo.

## Letras

Koei pide as letras a Apple Music, para o que tes que ter iniciado sesión. Se non as
ten, búscaas en [LRCLIB](https://lrclib.net) e [NetEase](https://music.163.com), que
reciben o título e o artista da canción. Faino mentres o panel está visible. Para
evitalo, desactiva **Buscar letras en Internet** nas preferencias, co que tampouco se
piden a Apple Music.

As letras atopadas gárdanse nunha caché, así que non se buscan outra vez nin
necesitan Internet. Xunto á súa orixe indícase cando veñen dela. As de LRCLIB e
NetEase substitúense se Apple Music ten a letra, agás que sigan a canción e as de
Apple Music non.

As letras con tempos seguen a canción. Preme nunha liña para ir a ese momento. Se
as desprazas, deixan de seguir a canción durante 5 segundos.

- **Idioma** mostra a letra no teu idioma, e ao premelo outra vez volve a orixinal.
  A tradución faina Google, que recibe a letra; non se envía nada ata que o
  activas, e entón tradúcese cada canción ata que o desactives. O idioma é o de
  Koei, agás que escollas outro nas preferencias. Cada tradución gárdase, así que só
  se pide unha vez.
- **Romanizar**, na lista dese botón, mostra o xaponés e o coreano co alfabeto latino. Moitos
  caracteres xaponeses teñen varias lecturas, así que pode haber erros.
- **Buscar…** atopa unha canción que ten outro nome neses servizos. A que
  escollas lémbrase para esa canción ata que premas **Esquecer a escolla**.
  A súa letra descárgase e substitúe a que tiña a canción, despois de preguntarche.
- **Restaurar a letra anterior**, na lista dese botón, volve á que se substituíu.
  Se a escolles outra vez, volve a nova.
- **Editar**, na lista dese botón, cambia a letra e gárdaa para ese título,
  artista e álbum. As liñas poden comezar co seu tempo, como `[01:23.45]`. Borra
  todo o texto para volver á letra dos servizos. Sen a busca de letras en
  Internet, o botón é este.

## Historial

**Historial**, na barra lateral, ten as últimas cancións que tocaches. O menú
**Historial** borra as cancións e as buscas.

## Bandexa do sistema

Minimiza a xanela para ocultala na bandexa do sistema; a música segue soando. Fai
clic na icona para mostrar ou ocultar a xanela, ou clic dereito para ver os
controis.

Ao pechar a xanela péchase Koei, agás que escollas nas preferencias que siga na
bandexa. Nese caso, sae desde o menú da icona ou con Ctrl+Q.

En Wayland, minimizar á bandexa necesita KDE Plasma e dbus-python. Se non hai
bandexa do sistema, a xanela minimízase e péchase coma sempre.

## Preferencias

Ábreas con **Preferencias > Configurar Koei…**

| Opción | Que fai |
|---|---|
| **Cancións tocadas que se lembran:** | Tamaño do historial. Con **Ningunha** non se garda nada. |
| **Buscas que se lembran:** | O mesmo para as buscas |
| **Buscar letras en Internet** | Usa os servizos de letras |
| **Traducir as letras a:** | Idioma das traducións |
| **Gardar a cola ao pechar** | Se está desactivada, Koei comeza coa cola baleira |
| **Continuar onde o deixaches** | Se está desactivada, a cola volve, pero a música non comeza soa |
| **Seguir na bandexa do sistema ao pechar a xanela** | Pechar a xanela ocúltaa en vez de saír |

## Idioma

Koei está en inglés, español e galego, e usa o idioma do teu escritorio. Para usar
outro, ábreo coa variable `LANGUAGE`, por exemplo `LANGUAGE=es koei`.

## Atallos de teclado

| Teclas | Acción |
|---|---|
| Ctrl+Espazo | Reproducir ou pausar |
| Ctrl+Esquerda, Ctrl+Dereita | Canción anterior ou seguinte |
| Ctrl+F | Buscar |
| Alt+Esquerda | Volver atrás |
| F9 | Mostrar ou ocultar o panel da canción |
| Alt+Arriba, Alt+Abaixo | Mover as cancións seleccionadas da cola |
| Alt+Maiús+Arriba, Alt+Maiús+Abaixo | Mover o álbum na cola |
| Ctrl+S | Gardar a cola |
| F2, Supr | Cambiar o nome da cola gardada ou cartafol seleccionado, ou borralo |
| Ctrl+Maiús+A | Seleccionar o álbum na cola |
| Supr, Maiús+Supr | Quitar da cola as cancións seleccionadas, ou o álbum |
| F1 | Abrir este manual |
| Ctrl+Q | Saír |

As teclas multimedia, os trebellos do escritorio e `playerctl` tamén controlan
Koei, mediante MPRIS. Fai falta dbus-python. MPRIS tamén lles dá a letra da
canción, cos seus tempos se os ten; as novas só se buscan mentres o panel está visible.

## Opcións da liña de ordes

| Opción | Descrición |
|---|---|
| `--widevine-path RUTA` | Ruta de `libwidevinecdm.so`, se non se atopa |
| `--url URL` | Enderezo do reprodutor web |
| `--user-agent TEXTO` | Identificación do navegador que se envía á web |
| `--debug` | Mostra as mensaxes e as peticións do reprodutor web |

## Solución de problemas

- *Di que falta o módulo DRM Widevine*: instala Google Chrome, ou reproduce algo
  protexido en Firefox, ou indica a ruta con `--widevine-path`.
- *Di que falta o códec AAC*: o teu QtWebEngine compilouse sen códecs
  propietarios. Busca outro paquete na túa distribución e comproba que non esteas
  a usar o PySide6 de PyPI.
- *Só soan 30 segundos de cada canción*: non iniciaches sesión ou a conta non
  ten subscrición.
- *Di que Google recibiu demasiadas peticións*: o seu servizo ten un límite, no que
  contan tamén as doutros programas e dispositivos da túa rede. Koei agarda antes de
  volver preguntar, e as letras xa traducidas seguen funcionando.
- *Outra cousa*: executa `koei --debug`. Antes de compartir o resultado,
  comproba que non conteña datos persoais.

## Os teus datos

- `~/.local/share/iserantes/koei`: a sesión web, en `web`, a cola, en `queue.json`, as
  colas gardadas, en `saved_queues.json`, e as letras e cancións que gardaches. Trátaa como privada, porque mantén a túa sesión
  iniciada.
- `~/.config/iserantes/koei`: as preferencias e o historial de cancións e buscas.
- `~/.cache/iserantes/koei`: as portadas.

Borra estes cartafoles para comezar de cero.
