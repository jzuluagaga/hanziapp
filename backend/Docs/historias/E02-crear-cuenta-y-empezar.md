# E02 · Crear cuenta y empezar

**Tope de extensión:** 160 líneas. **Estado:** primera versión (22 nov 2026). En V1 solo se detallan HU-E02-01, HU-E02-02 y HU-E02-03.

---

### HU-E02-01 · Crear mi cuenta
**Como** alumno de una clase **quiero** registrarme con mi correo desde el enlace que me dio el profesor **para** empezar a estudiar ese mismo día.
**Corte:** V1a · **Tipo:** U · **Reglas:** R-CTA-05, R-CTA-10, R-DAT-01, R-DAT-02, R-DAT-03, R-CTA-03, R-CTA-04 · **Necesita:** HU-E00-03, HU-E00-04

| # | Criterio de aceptación | Prueba |
|---|---|---|
| 1 | Dado el formulario, cuando falta aceptar la política vigente o declarar la mayoría de edad, entonces no se crea la cuenta y se indica cuál falta | `test_e02_01_requires_policy_and_adult` |
| 2 | Dado datos válidos, cuando se registra, entonces se crean la cuenta, el perfil con valores iniciales, la concesión Free, la aceptación de la política con su versión y un consentimiento por finalidad, con los opcionales desmarcados salvo que los marque | `test_e02_01_creates_account_profile_grant_consents` |
| 3 | Dado un enlace con código de cohorte, cuando se registra, entonces la cohorte queda en la cuenta y acompaña a sus eventos | `test_e02_01_cohort_saved_and_in_events` |
| 4 | Dado un correo ya registrado, cuando se intenta otra vez, entonces se rechaza con `email_taken` y no se crea una segunda cuenta | `test_e02_01_duplicate_email_rejected` |
| 5 | Dado una contraseña débil, cuando se envía, entonces se rechaza con `weak_password` | `test_e02_01_weak_password_rejected` |
| 6 | Dado la página de registro, cuando la visita un buscador, entonces pide no ser indexada | `e2e_signup_page_is_noindex` |

- **Derechos:** toda cuenta nueva recibe la concesión por defecto Free (`R-DER-05`).
- **Idioma:** claves `signup.*` y las de error; no depende del idioma de estudio.
- **Guardado:** si la red cae al enviar, el formulario conserva lo escrito y no se crea nada a medias: la cuenta, su perfil, su concesión y sus consentimientos se crean en una sola transacción.
- **Analítica:** `account_registered`, `policy_accepted`.
- **Datos personales:** nombre, correo, contraseña derivada, cohorte, aceptación y consentimientos; se borran con la cuenta (`HU-E10-03`).
- **Fuera de alcance:** conservar lo hecho como invitado (`R-CTA-03`, V2); verificación de correo (V2).

### HU-E02-02 · Acceder y recuperar mi contraseña
**Como** estudiante **quiero** entrar, salir y recuperar el acceso sin ayuda **para** estudiar desde cualquier dispositivo.
**Corte:** V1a · **Tipo:** U · **Reglas:** R-CTA-01, R-CTA-08, R-CTA-09 · **Necesita:** HU-E02-01

| # | Criterio de aceptación | Prueba |
|---|---|---|
| 1 | Dado credenciales correctas, cuando accede, entonces recibe sus credenciales de acceso y la interfaz las guarda solo en cookie httpOnly | `test_e02_02_login_returns_tokens` |
| 2 | Dado cinco intentos fallidos en quince minutos, cuando intenta otra vez, entonces el acceso a ese correo se bloquea quince minutos con el mismo mensaje exista o no el correo | `test_login_lockout` |
| 3 | Dado una cuenta suspendida, cuando intenta acceder con la contraseña correcta, entonces se rechaza con `account_suspended` y sus datos siguen intactos | `test_e02_02_suspended_account_cannot_login` |
| 4 | Dado una solicitud de recuperación, cuando se envía, entonces la respuesta es la misma exista o no el correo; el enlace fija una contraseña nueva una sola vez | `test_e02_02_password_reset_flow` |
| 5 | Dado muchas peticiones seguidas a registro, acceso o recuperación desde una dirección, cuando se pasa el límite, entonces se responde `rate_limited` | `test_rate_limit_auth_endpoints` |
| 6 | Dado un estudiante con acceso, cuando cierra el acceso, entonces se borran las cookies y las rutas privadas lo llevan a acceder | `e2e_logout_clears_access` |

- **Derechos:** no aplica.
- **Idioma:** claves `login.*`, `recover.*` y las de error.
- **Guardado:** no aplica.
- **Analítica:** `login_succeeded`, `login_failed`, `password_reset_completed`.
- **Datos personales:** guarda los intentos fallidos por correo durante la ventana de bloqueo; no se guarda la dirección de red en eventos.
- **Fuera de alcance:** acceso con Google (`HU-E02-03`, V1b).

### HU-E02-03 · Entrar con Google
**Como** alumno **quiero** entrar, o crear mi cuenta, con mi cuenta de Google **para** empezar a estudiar sin inventar otra contraseña.
**Corte:** V1b · **Tipo:** U · **Reglas:** R-CTA-05, R-CTA-06, R-CTA-07, R-CTA-10, R-DAT-01, R-DAT-02, R-DAT-11 · **Necesita:** HU-E02-01, HU-E02-02

| # | Criterio de aceptación | Prueba |
|---|---|---|
| 1 | Dado un correo verificado por Google que coincide con una cuenta existente sin correo verificado, cuando entra con Google, entonces accede a esa cuenta, su correo queda verificado y su contraseña se invalida y se cierran sus sesiones (pudo ponerla otra persona que registró la cuenta antes) | `test_e02_03_links_existing_verified_account` |
| 2 | Dada una cuenta existente con el correo ya verificado, cuando entra con Google, entonces su contraseña sigue sirviendo | `test_e02_03_verified_account_keeps_password` |
| 3 | Dado un correo que Google no declara verificado, cuando intenta entrar, entonces se rechaza y no se crea ni se accede a ninguna cuenta | `test_e02_03_unverified_email_rejected` |
| 4 | Dado un token inválido, vencido o emitido para otro cliente, cuando se envía, entonces se rechaza | `test_e02_03_invalid_token_rejected` |
| 5 | Dado un correo sin cuenta, cuando entra con Google sin haber aceptado la política vigente ni declarado la mayoría de edad, entonces no se crea la cuenta y se pide ese consentimiento con `google_consent_required` | `test_e02_03_new_account_requires_policy_and_adult` |
| 6 | Dado un correo sin cuenta con la política aceptada y la mayoría de edad declarada, cuando se confirma, entonces la cuenta queda igual que una creada por correo (perfil, concesión Free, aceptación de la política y un consentimiento por finalidad), con el correo verificado y sin contraseña utilizable | `test_e02_03_new_account_like_email_signup` |
| 7 | Dado un correo sin cuenta que llega desde el enlace de su clase, cuando crea la cuenta con Google, entonces la cuenta queda en esa cohorte | `test_e02_03_new_account_keeps_class_cohort` |
| 8 | Dado el registro cerrado (`signup_mode`), cuando un correo sin cuenta entra con Google, entonces no se crea la cuenta | `test_e02_03_signup_closed_blocks_new_accounts` |
| 9 | Dado el botón de Google en acceso y registro, cuando la persona lo usa, entonces entra y llega a «Hoy» | `e2e_e02_03_google_button_signs_in` |

- **Derechos:** toda cuenta nueva por Google recibe la concesión por defecto Free (`R-DER-05`); entrar no consulta ninguna capacidad.
- **Idioma:** claves `auth.google.*` para el botón y las de error; las casillas de consentimiento reutilizan las de `signup.*`; no depende del idioma de estudio.
- **Guardado:** si la red cae, no se crea nada a medias: la cuenta, su perfil, su concesión y sus consentimientos se crean en una sola transacción. El token de Google no se guarda en ningún lado; si caduca antes de confirmar, la persona vuelve a pulsar el botón.
- **Analítica:** `login_succeeded`, `account_registered`, `policy_accepted`.
- **Datos personales:** correo verificado y nombre que entrega Google, más la aceptación y los consentimientos; no se guarda el token ni el identificador de Google; se borran con la cuenta (`HU-E10-03`). Google queda como proveedor de acceso en la política de datos (`R-DAT-11`).
- **Fuera de alcance:** vincular o desvincular Google desde el perfil; entrar con un correo de Google distinto al de la cuenta; otros proveedores; verificación de correo para cuentas creadas con contraseña (`HU-E02-04`).
