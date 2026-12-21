/**
 * The product name in running text.
 *
 * Written "Avertiq" and shown in capitals by CSS, the same way the wordmark
 * is: the accessible name stays one word, so a screen reader says it rather
 * than spelling out seven letters.
 */

import styles from "./ProductName.module.css";

export default function ProductName() {
  return <span className={styles.name}>Avertiq</span>;
}
