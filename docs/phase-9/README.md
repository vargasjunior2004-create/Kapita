# Fase 9 — Interfaz operativa

## Alcance implementado

Se integró una interfaz React/TypeScript con los endpoints existentes de FastAPI. Incluye inicio y cierre de sesión, renovación automática de tokens, navegación por rol y mensajes visibles para errores y operaciones completadas.

| Rol | Operaciones disponibles |
|---|---|
| Prestamista | Cola de cobranzas, cartera, alta de prestatarios y formalización de préstamos; detalle, pagos, condonaciones, reversiones, saldo a favor y asignaciones múltiples de cobradores |
| Cobrador | Cola limitada por sus asignaciones activas, préstamos asignados, registro de pagos y solicitudes de condonación/reversión |
| Prestatario | Portal de consulta de sus préstamos, cronogramas y movimientos |
| Administrador de plataforma | Sin acceso a operaciones de prestamistas |

El cliente API comparte tipos de respuesta, adjunta el token de acceso, renueva la sesión una vez ante un `401` y presenta errores del servidor. El cierre de sesión limpia los tokens locales aunque falle la revocación en el servidor y muestra una advertencia al volver al login.

En una ampliación posterior, el prestamista puede editar y cambiar el estado de un prestatario y crear su cuenta del portal desde la interfaz. Desactivar al prestatario también desactiva su cuenta de portal; volver a activarlo no reactiva automáticamente esa cuenta.

## Búsqueda y navegación

El módulo Prestatarios abre la búsqueda, separada del formulario de alta, sin consultar ni mostrar registros inicialmente. Se puede buscar por nombre, documento o teléfono al pulsar **Buscar**; con el campo vacío, el botón lista los registros visibles. Los resultados se presentan en páginas de 25 y desde cada uno se accede a la gestión existente. El alta conserva las validaciones y la comprobación de documentos duplicados del backend.

La búsqueda usa `GET /api/v1/borrowers/search` con `field` (`name`, `document` o `phone`), `query`, `page` y `page_size` (máximo 100). Devuelve `items`, `total`, `page` y `page_size`; los filtros parciales no distinguen mayúsculas y tratan `%` y `_` como caracteres literales. Conserva el alcance por tenant y asignaciones activas. La paginación refleja datos actuales y puede variar si cambian registros entre solicitudes. El endpoint original `GET /api/v1/borrowers` mantiene su formato para el formulario de préstamos.

La coincidencia parcial y el conteo pueden requerir recorrer registros del tenant; para carteras grandes se recomienda medir el plan de consulta antes de añadir índices especializados. Los términos de búsqueda pueden aparecer en registros de acceso HTTP y deben protegerse como datos personales.

En el detalle de un préstamo, **Cuotas** abre y cierra el cronograma vigente sin modificar sus datos ni los permisos de cobro.

### Portal del prestatario

El inicio muestra la próxima cuota pendiente entre los préstamos activos o atrasados,
ordenada por fecha ajustada (o programada si no hay ajuste). El resumen y el progreso
corresponden a un préstamo seleccionado. El saldo suma los saldos de las cuotas efectivas;
el importe pagado suma capital e interés aplicados, incluidos abonos parciales y saldo a
favor aplicado. Las condonaciones se muestran aparte y no se presentan como pagos.
El porcentaje compara el importe aplicado con el total acordado. Solo las cuotas con
estado `PAGADA` se cuentan como pagadas; las liquidadas por condonación no.

El portal reutiliza `/borrowers/me`, `/loans` y el detalle `/loans/{id}` para cada
préstamo, sin nuevos endpoints ni cambios de autorización. Historial permite elegir un
préstamo y abre la sección de movimientos del detalle existente. Los nombres, capital
y fecha de inicio ayudan a reconocer cada préstamo; no existe un número legible único.
Como las respuestas se solicitan por separado, no constituyen una captura atómica y la
carga aumenta con la cantidad de préstamos; conviene medirla en carteras grandes.

El propietario aprobó el rediseño del portal el 2026-12-06. La validación de
integración HTTP completa con datos reales sigue pendiente.

## Decisiones de interfaz

- Diseño responsive con barra lateral izquierda fija en escritorio y menú lateral desplegable en móviles y tabletas; foco visible y respeto a `prefers-reduced-motion`.
- La pantalla de cobro conserva el saldo pendiente como valor inicial; cualquier excedente no confirmado queda como saldo a favor, conforme al comportamiento del backend.
- La conversión de elementos de la cola al formulario de pago normaliza el identificador de cuota (`installment_id`).
- No se añadió lógica financiera al frontend: los cálculos, permisos, auditoría y persistencia permanecen en FastAPI.

## Validación

- `npm run build -- --outDir /tmp/appcredito-frontend-build`: aprobado, incluye `tsc -b` y Vite.
- `npm test`: 1 prueba aprobada; cubre login por rol, registro de pago desde la cola y cierre local ante fallo de revocación del servidor.
- `npm run lint`: aprobado sin errores ni advertencias.
- Revisión visual en navegador: escritorio y móvil a 390 px y 320 px; se corrigió el solapamiento del texto de bienvenida y el desbordamiento horizontal en el ancho mínimo.
- En la validación inicial se contrastaron rutas y payloads con los endpoints existentes, sin modificar backend ni base de datos.
- Ampliación de búsqueda y cuotas: 21 pruebas backend de prestatarios, préstamos y cobranzas; 12 pruebas frontend, lint, typecheck y build aprobados. Prueba de diseño a 320 px y escritorio con respuestas simuladas; sin desbordamiento horizontal en las vistas revisadas.

## Límites

- El dashboard y los reportes se implementan en la Fase 10, autorizada por el propietario el 2026-12-05.
- La reactivación de una cuenta del portal desactivada no está disponible en la interfaz; puede gestionarse mediante la API de usuarios con el permiso correspondiente.
- La validación de integración HTTP completa con una instancia de backend y datos reales queda pendiente de ejecutarse en el entorno local del propietario.

La Fase 9 fue aprobada por el propietario el 2026-12-04. La Fase 10 fue autorizada el 2026-12-05; su alcance y avances están en [docs/phase-10/README.md](../phase-10/README.md).
