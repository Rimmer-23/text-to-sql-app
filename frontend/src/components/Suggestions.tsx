import { motion } from "motion/react";

import { SPRING } from "../motion";

interface SuggestionsProps {
  questions: string[];
  onAsk: (question: string) => void;
}

export function Suggestions({ questions, onAsk }: SuggestionsProps) {
  return (
    <ul className="suggestions" aria-label="Suggested questions">
      {questions.map((question, index) => (
        <motion.li
          key={question}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ ...SPRING, delay: 0.35 + index * 0.06 }}
        >
          <button type="button" className="suggestion" onClick={() => onAsk(question)}>
            {question}
          </button>
        </motion.li>
      ))}
    </ul>
  );
}
