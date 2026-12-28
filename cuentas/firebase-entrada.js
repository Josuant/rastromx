export { initializeApp } from "firebase/app";
export { getAuth, connectAuthEmulator, GoogleAuthProvider, signInWithPopup, sendSignInLinkToEmail, isSignInWithEmailLink, signInWithEmailLink, signOut, deleteUser } from "firebase/auth";
export { getFirestore, connectFirestoreEmulator, doc, runTransaction, deleteDoc, serverTimestamp } from "firebase/firestore/lite";
