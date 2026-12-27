import { motion } from "motion/react";
import { Fragment } from "react";

import { SPRING } from "../motion";
import { Mark } from "./Mark";

/** The opening line of an empty chat; its words arrive one after another. */
export function Greeting({ title, text }: { title: string; text?: string }) {
  const words = title.split(" ");
  return (
    <motion.div
      className="greeting"
      exit={{ opacity: 0, y: -16, transition: { duration: 0.18 } }}
      transition={{ staggerChildren: 0.05, delayChildren: 0.15 }}
      initial="hidden"
      animate="shown"
    >
      <Mark state="assembling" />
      <h1 className="greeting-title">
        {words.map((word, index) => (
          <Fragment key={index}>
            <motion.span
              className="greeting-word"
              variants={{
                hidden: { opacity: 0, y: "0.4em", filter: "blur(6px)" },
                shown: { opacity: 1, y: 0, filter: "blur(0px)" },
              }}
              transition={SPRING}
            >
              {word}
            </motion.span>{" "}
          </Fragment>
        ))}
      </h1>
      {text && (
        <motion.p
          className="greeting-text"
          variants={{ hidden: { opacity: 0 }, shown: { opacity: 1 } }}
          transition={{ duration: 0.5 }}
        >
          {text}
        </motion.p>
      )}
    </motion.div>
  );
}
