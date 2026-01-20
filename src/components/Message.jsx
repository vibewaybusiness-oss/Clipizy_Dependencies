import React from 'react';
import './Message.css';
import PlayPauseButton from './PlayPauseButton';

const FileAttachment = ({ file }) => {
    const isAudio = file.name?.endsWith('.wav') || file.name?.endsWith('.mp3') || file.type?.startsWith('audio');

    return (
        <div className="attachment-card">
            {isAudio ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <PlayPauseButton className="small" />
                    <span style={{ fontSize: '16px' }}>🎵</span>
                    <span className="attachment-name">{file.name}</span>
                </div>
            ) : (
                <>
                    <div className="attachment-icon">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"></path>
                            <polyline points="13 2 13 9 20 9"></polyline>
                        </svg>
                    </div>
                    <div className="attachment-info">
                        <span className="attachment-name">{file.name}</span>
                        {file.size && <span className="attachment-size">{file.size}</span>}
                    </div>
                </>
            )}
        </div>
    );
};

const Message = ({ text, files = [], isSent = false, timestamp }) => {
    return (
        <div className={`message-container ${isSent ? 'sent' : ''}`}>
            {text && (
                <div className="message-bubble">
                    {text}
                </div>
            )}

            {files.length > 0 && (
                <div className="message-attachments">
                    {files.map((file, index) => (
                        <FileAttachment key={index} file={file} />
                    ))}
                </div>
            )}

            {timestamp && (
                <div className="message-meta">
                    {timestamp}
                </div>
            )}
        </div>
    );
};

export default Message;
