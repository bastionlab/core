/** this person's language, date and money format (a share-link visitor gets the defaults) */
export default defineEventHandler(event => event.context.share ? { lang: 'en', date: 'en-GB', money: 'de-DE' } : getLocalePrefs(event))
