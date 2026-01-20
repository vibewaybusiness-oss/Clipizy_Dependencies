import React, { useState } from 'react';
import './PlayPauseButton.css';

const PlayPauseButton = ({ onToggle, isPlaying: controlledIsPlaying, className = '' }) => {
  const [internalIsPlaying, setInternalIsPlaying] = useState(false);
  
  // Use controlled state if provided, otherwise use internal state
  const isPlaying = controlledIsPlaying !== undefined ? controlledIsPlaying : internalIsPlaying;
  
  const handleClick = () => {
    const newState = !isPlaying;
    
    if (controlledIsPlaying === undefined) {
      setInternalIsPlaying(newState);
    }
    
    if (onToggle) {
      onToggle(newState);
    }
  };

  return (
    <button
      className={`play-pause-button ${isPlaying ? 'playing' : ''} ${className}`}
      onClick={handleClick}
      aria-label={isPlaying ? 'Pause' : 'Play'}
      type="button"
    >
      <div className="icon-container">
        <div className="play-icon">
          <svg viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
            <path d="M8 4v16l10-8-10-8z"/>
          </svg>
        </div>
        <div className="pause-icon">
          <svg viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
            <path d="M6 4h4v16H6V4zm8 0h4v16h-4V4z"/>
          </svg>
        </div>
      </div>
    </button>
  );
};

export default PlayPauseButton;

